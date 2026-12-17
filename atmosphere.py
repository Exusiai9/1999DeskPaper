"""One audio mixer per desktop session. Keep music out of the WebEngine overlays."""
from pathlib import Path
from time import monotonic
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QPushButton, QSlider, QCheckBox)
from library import PanelDialog, PanelCombo, submit
import bgm
from desktop_audio import CoreAudio

AUDIO = "音频 (*.ogg *.opus *.mp3 *.flac *.wav *.m4a)"
DEFAULTS = dict(tracks=[], index=0, loop=False, autoplay=False, ambient="", video="",
                music=35, environment=20, voice=100, duck=True, other=False,
                weather="原景", pause_full=True, output_id="", output_name="")


class Atmosphere:
    def __init__(self, desk):
        self.desk = desk
        self.cfg = desk.state["atmosphere"] = {**DEFAULTS, **desk.state.get("atmosphere", {})}
        self.cfg.pop("lighting", None)
        self.cfg["tracks"] = list(self.cfg["tracks"])
        self.downloading = False
        self.refresh_tracks = None
        self.playing = self.cfg["autoplay"]
        self.players = {}
        self.sources = {}
        self.devices = None
        self.output_box = None
        self.output_device = None
        self.core = None
        self.next_refresh = self.busy_until = 0
        self.speakers = set()
        self.power = False
        self.timer = QTimer(desk)
        self.timer.timeout.connect(self.tick)
        self.timer.setInterval(200)
        if self.playing and (self.cfg["tracks"] or self.cfg["ambient"]):
            self.timer.start()
        QApplication.instance().aboutToQuit.connect(self.close)
        self.status = None
        self.message = ""

    def close(self):
        self.timer.stop()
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

    def skip(self, delta):
        if self.cfg["tracks"]:
            self.playing = True
            self.set("index", (self.cfg["index"] + delta) % len(self.cfg["tracks"]))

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
            if key == "music" and not self.cfg["loop"] and len(self.cfg["tracks"]) > 1:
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
        if watch:
            try:
                if not self.core:
                    self.core = CoreAudio()
                if now >= self.next_refresh:
                    self.core.programs("")
                    self.next_refresh = now + 3
                if self.core.peak(None) > 0.005:
                    self.busy_until = now + 2
            except OSError:
                self.next_refresh = 0
        elif self.core:
            self.core.close()
            self.core = None
            self.next_refresh = 0
        if self.playing and (track or c["ambient"]):
            self.ensure_outputs()
        offline = self.devices is not None and self.output_device is None
        blocked = self.power or offline or (watch and now < self.busy_until)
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
        if self.status:
            self.status.setText(self.message or ("等待音频设备" if offline and self.playing else
                "自动暂停" if blocked else
                "播放中" if play and (track or c["ambient"]) else "已暂停"))
            self.toggle.setText("暂停" if self.playing else "播放")
            if tracks:
                self.list.blockSignals(True)
                self.list.setCurrentIndex(c["index"] % len(tracks))
                self.list.blockSignals(False)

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
            known = {Path(item) for item in c["tracks"]}
            added = [item for item in paths if Path(item) not in known]
            c["tracks"].extend(added)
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
        d = PanelDialog(self.desk, "氛围制造机")
        c = self.cfg
        form = QFormLayout()
        form.setVerticalSpacing(10)
        d.body.addLayout(form)

        def button(row, title, action):
            b = QPushButton(title)
            b.clicked.connect(lambda: action())
            row.addWidget(b)
            return b

        def combo(key, items):
            widget = PanelCombo()
            widget.addItems(items)
            widget.setCurrentText(c[key])
            widget.currentTextChanged.connect(lambda v: self.set(key, v))
            return widget

        def file_row(key, title, formats):
            row = QHBoxLayout()
            label = QLabel()
            label.setFixedWidth(225)
            def show():
                label.setText(label.fontMetrics().elidedText(Path(c[key]).name or "未选择",
                              Qt.TextElideMode.ElideMiddle, 220))
                label.setToolTip(c[key])
            def choose():
                path = QFileDialog.getOpenFileName(d, title, "", formats)[0]
                if path:
                    self.message = ""
                    self.set(key, path)
                    show()
            def clear():
                self.set(key, "")
                show()
            show()
            row.addWidget(label)
            button(row, "选择", choose)
            button(row, "清除", clear)
            form.addRow(title, row)

        file_row("video", "循环背景", "视频 (*.webm *.mp4)")
        form.addRow("天气", combo("weather", ["原景", "细雨", "飘雪", "浮尘"]))
        self.list = PanelCombo()
        self.list.setFixedWidth(410)
        form.addRow("唱片", self.list)
        def refresh():
            self.list.blockSignals(True)
            self.list.clear()
            for path in c["tracks"]:
                self.list.addItem(Path(path).stem, path)
            self.list.setCurrentIndex(c["index"] if c["tracks"] else -1)
            self.list.blockSignals(False)
        def add():
            paths = QFileDialog.getOpenFileNames(d, "添加唱片", "", AUDIO)[0]
            if paths:
                self.message = ""
                c["tracks"] = list(dict.fromkeys(c["tracks"] + paths))
                c["index"] = c["tracks"].index(paths[0])
                refresh()
                self.playing = True
                self.desk.save_scene()
                self.tick()
        def remove():
            if c["tracks"]:
                c["tracks"].pop(c["index"])
                c["index"] %= max(1, len(c["tracks"]))
                refresh()
                self.desk.save_scene()
                self.tick()
        def toggle():
            self.message = ""
            self.playing = not self.playing
            self.tick()
        refresh()
        self.list.currentIndexChanged.connect(lambda i: self.set("index", i))
        row = QHBoxLayout()
        button(row, "添加", add)
        button(row, "移除", remove)
        button(row, "上一首", lambda: self.skip(-1))
        self.toggle = button(row, "播放", toggle)
        button(row, "下一首", lambda: self.skip(1))
        form.addRow(row)
        file_row("ambient", "环境音", AUDIO)
        self.ensure_outputs()
        self.output_box = PanelCombo()
        self.output_box.setFixedWidth(410)
        self.refresh_outputs()
        self.output_box.activated.connect(self.select_output)
        form.addRow("音频输出", self.output_box)
        for key, name in (("music","音乐"), ("environment","环境"), ("voice","台词")):
            row = QHBoxLayout()
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(c[key])
            slider.setTracking(False)
            slider.setAccessibleName(name)
            label = QLabel(f"{c[key]}%")
            label.setFixedWidth(50)
            slider.sliderMoved.connect(lambda v, l=label: l.setText(f"{v}%"))
            slider.valueChanged.connect(lambda v, k=key, l=label: (l.setText(f"{v}%"), self.set(k,v)))
            row.addWidget(slider)
            row.addWidget(label)
            form.addRow(name, row)
        for pair in ((("duck","台词期间压低音乐"),("other","其他程序出声时暂停")),
                     (("loop","单曲循环"),("autoplay","启动时播放"),("pause_full","全屏暂停声音"))):
            row = QHBoxLayout()
            for key, name in pair:
                check = QCheckBox(name)
                check.setChecked(c[key])
                check.toggled.connect(lambda on, k=key: self.set(k,on))
                row.addWidget(check)
            form.addRow(row)
        row = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        self.refresh_tracks = refresh
        self.download = button(row, "下载中…" if self.downloading else "同步原声", self.download_music)
        self.download.setEnabled(not self.downloading)
        button(row, "UTTU 曲库 ↗", lambda: QDesktopServices.openUrl(QUrl("https://uttu.merui.net/music/list/")))
        form.addRow(row)
        if not c.get("bgm_ready") or any(
                Path(p).parent == self.desk.store / "music" and not Path(p).is_file()
                for p in c["tracks"]):
            self.download_music()
        self.tick()
        d.exec()
        self.output_box = None
        self.refresh_tracks = None
        self.status = None
        d.deleteLater()
