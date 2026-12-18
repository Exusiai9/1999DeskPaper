"""One audio mixer per desktop session. Keep music out of the WebEngine overlays."""
from pathlib import Path
from time import monotonic
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWidgets import QApplication
from library import submit
import bgm
from desktop_audio import CoreAudio

AUDIO = "音频 (*.ogg *.opus *.mp3 *.flac *.wav *.m4a)"
DEFAULTS = dict(tracks=[], index=0, loop=False, autoplay=False, ambient="", video="",
                music=35, environment=20, voice=100, duck=True, other=False,
                weather="原景", pause_full=True, output_id="", output_name="")


class PlaybackGate:
    """Debounce each program separately. Times are monotonic seconds."""
    THRESHOLD = 0.02
    START = 0.8
    RELEASE = 3.0

    def __init__(self):
        self.recent = ""
        self.reset()

    def reset(self):
        self.since = {}
        self.previous = None
        self.trigger = ""
        self.last_loud = 0

    def sample(self, now, levels, excluded):
        loud = {k: v for k, v in levels.items() if v >= self.THRESHOLD and k not in excluded}
        # A stalled UI or resume from sleep cannot count as continuous audio.
        if self.previous is not None and now - self.previous > 0.55:
            self.since.clear()
        self.previous = now
        self.since = {k: self.since.get(k, now) for k in loud}
        ready = [k for k in loud if now >= self.since[k] + self.START]
        if ready:
            self.trigger = self.recent = max(ready, key=loud.get)
        if self.trigger in loud:
            self.last_loud = now
        elif self.trigger in excluded or now >= self.last_loud + self.RELEASE:
            self.trigger = ""
        return self.trigger


class Atmosphere:
    def __init__(self, desk):
        self.desk = desk
        self.cfg = desk.state["atmosphere"] = {**DEFAULTS, **desk.state.get("atmosphere", {})}
        self.cfg.pop("lighting", None)
        c = self.cfg
        directory = desk.store / "music"
        tracks = list(c["tracks"])
        lists = c.setdefault("playlists", {
            "原声曲库": [p for p in tracks if Path(p).parent == directory],
            "本地音乐": [p for p in tracks if Path(p).parent != directory],
            "默认歌单": tracks,
        })
        active = c.setdefault("active","默认歌单")
        c["tracks"] = lists[active]
        c.setdefault("mode","单曲循环" if c.pop("loop",False) else "列表循环")
        self.resume = c.get("position",0)
        self.panel = self.refresh_levels = None
        self.volume_save = QTimer(desk)
        self.volume_save.setSingleShot(True)
        self.volume_save.timeout.connect(lambda: desk.save_scene(update=False))
        self.downloading = False
        self.refresh_tracks = None
        self.playing = self.cfg["autoplay"]
        self.players = {}
        self.sources = {}
        self.devices = None
        self.output_box = None
        self.output_device = None
        self.core = None
        self.next_refresh = 0
        self.gate = PlaybackGate()
        self.speakers = set()
        self.power = False
        self.timer = QTimer(desk)
        self.timer.timeout.connect(self.tick)
        self.timer.setInterval(200)
        if self.playing and (self.cfg["tracks"] or self.cfg["ambient"]):
            self.timer.start()
        QApplication.instance().aboutToQuit.connect(self.close)
        self.message = ""

    def close(self):
        self.timer.stop()
        self.volume_save.stop()
        self.remember()
        self.desk.save_scene(update=False)
        if self.core:
            self.core.close()
            self.core = None
        for player, _ in self.players.values():
            player.stop()

    def visual(self):
        c = self.cfg
        return dict(video=QUrl.fromLocalFile(c["video"]).toString() if c["video"] else "",
                    weather=c["weather"], voice=c["voice"]/100)

    def set(self, key, value):
        self.cfg[key] = value
        self.desk.save_scene()
        self.tick()

    def volume(self, key, value):
        self.cfg[key] = value
        if key == "voice":
            for window in self.desk.input.windows():
                self.desk.input.broadcast(window, f"window.setVoiceVolume?.({value/100})")
        self.volume_save.start(240)
        if self.refresh_levels:
            self.refresh_levels()

    def current(self):
        tracks = self.cfg["tracks"]
        return tracks[self.cfg["index"] % len(tracks)] if tracks else ""

    def remember(self):
        if "music" in self.players and self.current() == self.sources.get("music"):
            player = self.players["music"][0]
            if not self.resume and player.duration() > 0:
                self.cfg["position"] = player.position()

    def toggle_play(self):
        self.message = ""
        self.remember()
        self.playing = not self.playing
        self.desk.save_scene()
        self.tick()

    def select(self, name, index, play=True):
        c = self.cfg
        c["active"] = name
        c["tracks"] = c["playlists"][name]
        c["index"] = index
        self.resume = c["position"] = 0
        if self.current() and self.current() == self.sources.get("music"):
            self.players["music"][0].setPosition(0)
        self.playing = play
        self.message = ""
        self.desk.save_scene()
        self.tick()

    def skip(self, delta):
        from random import randrange
        c = self.cfg
        n = len(c["tracks"])
        if not n:
            return
        if c["mode"] == "随机播放" and n > 1:
            delta = randrange(1, n)
        self.select(c["active"], (c["index"] + delta) % n)

    def restore_position(self, duration):
        if duration > 0 and self.resume and self.current() == self.sources.get("music"):
            position, self.resume = self.resume, 0
            if position < duration:
                self.players["music"][0].setPosition(position)



    def error(self, message):
        self.message = message
        self.desk.tray.showMessage("氛围制造机", message)

    def ensure_outputs(self):
        if self.devices is None:
            from PySide6.QtMultimedia import QMediaDevices
            self.devices = QMediaDevices(self.desk)
            self.devices.audioOutputsChanged.connect(self.refresh_outputs)
            self.refresh_outputs()

    def refresh_outputs(self):
        default = self.devices.defaultAudioOutput()
        devices = {bytes(d.id()).hex(): d for d in self.devices.audioOutputs()}
        selected = self.cfg["output_id"]
        device = devices.get(selected) if selected else default
        self.output_device = None if device is None or device.isNull() else device
        # A disconnected pinned device must not redirect private playback to speakers.
        for player, output in self.players.values():
            if self.output_device is None:
                output.setMuted(True)
                player.pause()
            else:
                output.setDevice(self.output_device)
                output.setMuted(False)
        box = self.output_box
        if box is not None:
            box.blockSignals(True)
            box.clear()
            box.addItem("跟随系统 · " + (default.description() or "无可用设备"), "")
            for key, item in devices.items():
                box.addItem(item.description(), key)
            if selected and selected not in devices:
                box.addItem(self.cfg["output_name"] + "（未连接）", selected)
            box.setCurrentIndex(box.findData(selected) if selected else 0)
            box.setToolTip(box.currentText())
            box.blockSignals(False)

    def select_output(self, index):
        self.cfg["output_id"] = self.output_box.itemData(index) or ""
        self.cfg["output_name"] = self.output_box.itemText(index) if self.cfg["output_id"] else ""
        self.refresh_outputs()
        self.desk.save_scene()
        self.tick()

    def channel(self, key, path, volume, play):
        from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
        if key not in self.players:
            if not path or not play:
                return
            player = QMediaPlayer(self.desk)
            output = QAudioOutput(self.output_device, player)
            output.setVolume(0)
            player.setAudioOutput(output)
            player.errorOccurred.connect(lambda *_: self.error(player.errorString()))
            self.players[key] = player, output
            if key == "music":
                player.durationChanged.connect(self.restore_position)
        player, output = self.players[key]
        changed = self.sources.get(key) != path
        target = volume if play and not changed else 0
        level = output.volume()
        level += max(-0.12, min(0.12, target - level))
        output.setVolume(max(0, level))
        if changed and level < 0.001:
            self.sources[key] = path
            player.setSource(QUrl.fromLocalFile(path) if path else QUrl())
        if not path or not play:
            if level < 0.001 or self.power:
                player.pause()
            return
        if changed and level >= 0.001:
            return
        if player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
            if key == "music" and self.cfg["mode"] != "单曲循环":
                if self.cfg["mode"] == "顺序播放" and self.cfg["index"] >= len(self.cfg["tracks"])-1:
                    self.playing = False
                    self.cfg["index"] = self.cfg["position"] = 0
                    player.setPosition(0)
                    self.desk.save_scene()
                    return
                if len(self.cfg["tracks"]) > 1:
                    self.skip(1)
                    return
            player.setPosition(0)
        if (player.mediaStatus() != QMediaPlayer.MediaStatus.InvalidMedia
                and player.playbackState() != QMediaPlayer.PlaybackState.PlayingState):
            player.play()

    def tick(self):
        c = self.cfg
        tracks = c["tracks"]
        track = tracks[c["index"] % len(tracks)] if tracks else ""
        now = monotonic()
        watch = self.playing and (track or c["ambient"]) and c["other"] and not self.power
        trigger = ""
        if watch:
            levels = {}
            try:
                if not self.core:
                    self.core = CoreAudio()
                if now >= self.next_refresh:
                    self.next_refresh = now + 2
                    self.core.programs("", check_volume=True)
                levels = self.core.audible_peaks(c.get("excluded_apps", ()))
            except OSError:
                self.gate.since.clear()
            trigger = self.gate.sample(now, levels, c.get("excluded_apps", []))
        else:
            self.gate.reset()
            if self.core:
                self.core.close()
                self.core = None
                self.next_refresh = 0
        if self.playing and (track or c["ambient"]):
            self.ensure_outputs()
        offline = self.devices is not None and self.output_device is None
        blocked = self.power or offline or bool(trigger)
        play = self.playing and not blocked
        if self.playing and (track or c["ambient"]) and not self.timer.isActive():
            self.timer.start()
        if play and track and c["duck"]:
            views = [self.desk.character_stage]
            if self.desk.second and self.desk.second.ready:
                second = self.desk.second
                overlay = getattr(second, "character_overlay", None)
                views.append(overlay.view if overlay and overlay.active else second.stage)
            self.speakers.intersection_update(map(id, views))
            for view in views:
                view.page().runJavaScript("Boolean(window.deskSpeaking)",
                    lambda active, k=id(view): (self.speakers.add if active else self.speakers.discard)(k))
        else:
            self.speakers.clear()
        if self.players or (play and (track or c["ambient"])):
            self.channel("music", track, c["music"] / 100 * (0.25 if self.speakers else 1), play)
            self.channel("ambient", c["ambient"], c["environment"] / 100, play)
        if (not self.playing or not (track or c["ambient"])) and all(
                output.volume() < 0.001 for _, output in self.players.values()):
            self.timer.stop()
        if self.panel:
            if not self.playing:
                status = self.message or "已暂停"
            elif offline:
                status = "等待音频设备"
            elif self.power:
                status = "锁屏暂停" if self.desk.input.locked else "全屏暂停"
            elif trigger:
                reason = "自动暂停" if trigger in self.gate.since else "等待恢复"
                status = f"{reason} · {Path(trigger).name}"
            elif self.speakers:
                status = "台词播放中 · 音乐已调低"
            else:
                status = self.message or ("播放中" if track or c["ambient"] else "未选择曲目")
            self.panel.update_player(status)

    def download_music(self):
        if self.downloading:
            return
        self.downloading = True
        self.download.setEnabled(False)
        self.download.setText("下载中…")
        self.message = ""

        def finished(result, error):
            self.downloading = False
            paths, errors = ([], [error]) if error else result
            c = self.cfg
            catalog = c["playlists"]["原声曲库"]
            catalog.extend(p for p in paths if p not in catalog)
            if not c.get("bgm_ready") and not c["tracks"] and c["active"] == "默认歌单":
                c["tracks"].extend(catalog)
            c["bgm_ready"] = not errors
            self.desk.save_scene()
            if self.refresh_tracks:
                self.refresh_tracks()
                self.download.setEnabled(True)
                self.download.setText("重试下载" if errors else "同步原声")
                self.download.setToolTip("\n".join(errors))
            if errors:
                self.message = f"已缓存 {len(paths)} 首，{len(errors)} 首失败"
            elif not self.playing:
                self.message = f"已缓存 {len(paths)} 首原声"
            self.tick()

        directory = self.desk.store / "music"
        submit(lambda: bgm.sync(directory), finished)

    def dialog(self):
        from music_panel import MusicPanel
        if self.panel:
            self.panel.raise_()
            self.panel.activateWindow()
            return
        self.panel = MusicPanel(self)
        self.tick()
        self.panel.exec()
        self.remember()
        self.desk.save_scene()
        self.panel.deleteLater()
        self.panel = self.refresh_tracks = self.refresh_levels = self.output_box = None
