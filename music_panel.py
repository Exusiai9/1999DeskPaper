"""Playlist browser independent of the playing queue."""
from pathlib import Path
from PySide6.QtCore import Qt, QSignalBlocker, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QSlider, QStackedWidget, QVBoxLayout, QWidget)
from library import PanelDialog, PanelCombo
from quick_controls import Volume, VOLUMES
from atmosphere import AUDIO

ORIGINAL = "原声曲库"
LOCAL = "本地音乐"


def button(row, title, fn):
    widget = QPushButton(title)
    widget.setAutoDefault(False)
    widget.clicked.connect(lambda: fn())
    row.addWidget(widget)
    return widget


def clock(ms):
    minutes, seconds = divmod(ms // 1000, 60)
    return f"{minutes:02}:{seconds:02}"


class MusicPanel(PanelDialog):
    def __init__(self, mix):
        super().__init__(mix.desk, "氛围制造机", resizable=True)
        self.mix, self.c = mix, mix.cfg
        self.lists = self.c["playlists"]
        self.name = self.c["active"]
        self.setStyleSheet(self.styleSheet() + """
            QListWidget {background:#211e1b;color:#eadfc8;border:1px solid #514435;
                         border-radius:6px;padding:4px;outline:none}
            QListWidget#playlistNav::item, QListWidget#playlistTracks::item {height:34px;padding:0 9px;border-radius:4px}
            QListWidget#playlistNav::item:selected, QListWidget#playlistTracks::item:selected {background:#584735;color:#ffe5b6}
            QListWidget::item:hover:!selected {background:#352e26}
            QLabel#recordTitle {font-size:16px;font-weight:600;color:#eac68e}
        """)
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)
        browser = QWidget()
        self.stack.addWidget(browser)
        main = QHBoxLayout(browser)
        main.setContentsMargins(0,0,0,0)
        side = QVBoxLayout()
        main.addLayout(side)
        self.nav = QListWidget()
        self.nav.setObjectName("playlistNav")
        self.nav.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.nav.setFixedWidth(175)
        self.nav.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.nav.model().rowsMoved.connect(self.reorder_lists)
        self.nav.currentTextChanged.connect(self.browse)
        side.addWidget(self.nav)
        button(side, "＋ 新建歌单", lambda: self.name_list(False))
        right = QVBoxLayout()
        main.addLayout(right, 1)
        row = QHBoxLayout()
        right.addLayout(row)
        self.heading = QLabel()
        self.heading.setObjectName("recordTitle")
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.heading, 1)
        self.rename = button(row, "改名", lambda: self.name_list(True))
        self.delete = button(row, "删除歌单", self.remove_list)
        mix.download = button(row, "下载中…" if mix.downloading else "同步原声", mix.download_music)
        mix.download.setEnabled(not mix.downloading)
        self.tracks = QListWidget()
        self.tracks.setObjectName("playlistTracks")
        self.tracks.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tracks.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.tracks.model().rowsMoved.connect(self.reorder)
        self.tracks.itemDoubleClicked.connect(self.play_item)
        right.addWidget(self.tracks, 1)
        row = QHBoxLayout()
        right.addLayout(row)
        self.add = button(row, "导入音频", self.import_files)
        self.remove = button(row, "移除", self.remove_tracks)
        row.addStretch()
        self.target = PanelCombo()
        self.target.setFixedWidth(145)
        row.addWidget(self.target)
        button(row, "加入歌单", self.copy_tracks)
        self.settings()
        row = QHBoxLayout()
        self.body.addLayout(row)
        self.now = QLabel()
        self.now.setObjectName("recordTitle")
        row.addWidget(self.now, 1)
        self.status = QLabel()
        self.status.setMaximumWidth(230)
        row.addWidget(self.status)
        self.more = button(row, "环境与音频设置", self.switch)
        row = QHBoxLayout()
        self.body.addLayout(row)
        self.progress = QSlider(Qt.Orientation.Horizontal)
        self.progress.setAccessibleName("播放进度")
        self.progress.setTracking(False)
        self.progress.valueChanged.connect(self.seek)
        self.time = QLabel()
        self.progress.sliderMoved.connect(lambda pos: self.time.setText(
            f"{clock(pos)} / {clock(self.progress.maximum())}"))
        row.addWidget(self.progress,1)
        row.addWidget(self.time)
        row = QHBoxLayout()
        self.body.addLayout(row)
        mode = PanelCombo()
        mode.addItems(["顺序播放","列表循环","单曲循环","随机播放"])
        mode.setCurrentText(self.c["mode"])
        mode.currentTextChanged.connect(lambda text: mix.set("mode", text))
        row.addWidget(mode)
        button(row,"上一首", lambda: mix.skip(-1))
        self.play = button(row,"播放", self.toggle)
        button(row,"下一首", lambda: mix.skip(1))
        self.levels.append(Volume(mix,*VOLUMES[0]))
        row.addWidget(self.levels[-1],1)
        mix.refresh_levels = self.sync_levels
        mix.refresh_tracks = self.refresh
        self.refresh()
        self.last_played = None
        self.resize(785,530)
        if not self.c.get("bgm_ready") or any(not Path(p).is_file() for p in self.lists[ORIGINAL]):
            mix.download_music()

    def sync_levels(self):
        for widget in self.levels:
            widget.sync()

    def refresh(self):
        with QSignalBlocker(self.nav):
            self.nav.clear()
            self.nav.addItems(list(self.lists))
            for i in range(self.nav.count()):
                item = self.nav.item(i)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            self.nav.setCurrentRow(list(self.lists).index(self.name))
        old_target = self.target.currentText()
        self.target.clear()
        self.target.addItems([n for n in self.lists if n not in (ORIGINAL,LOCAL)])
        if old_target in self.lists:
            self.target.setCurrentText(old_target)
        self.browse(self.name)

    def browse(self, name):
        if name not in self.lists:
            return
        self.name = name
        paths = self.lists[name]
        self.heading.setText(self.heading.fontMetrics().elidedText(
            name, Qt.TextElideMode.ElideRight, 195) + f"   ·   {len(paths)} 首")
        for w in (self.rename,self.delete):
            w.setVisible(name not in (ORIGINAL,LOCAL))
        self.delete.setToolTip("至少保留一个歌单" if len(self.lists)<=3 else "删除歌单，保留文件")
        self.remove.setVisible(name!=ORIGINAL)
        self.add.setVisible(name!=ORIGINAL)
        self.tracks.clear()
        self.tracks.setToolTip("双击播放，拖动调整顺序。按住 Ctrl 或 Shift 多选。")
        self.tracks.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        for path in paths:
            item = QListWidgetItem(Path(path).stem)
            item.setData(Qt.ItemDataRole.UserRole,path)
            item.setToolTip(path)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            self.tracks.addItem(item)
        self.mark()

    def mark(self):
        self.last_played = (self.c["active"],self.mix.current())
        self.delete.setEnabled(len(self.lists)>3)
        for i in range(self.tracks.count()):
            item = self.tracks.item(i)
            path = item.data(Qt.ItemDataRole.UserRole)
            prefix = "▶" if (self.name,path)==self.last_played else f"{i+1:02}"
            item.setText(prefix+"    "+Path(path).stem)

    def name_list(self, rename):
        name, ok = QInputDialog.getText(self,"歌单","歌单名称",text=self.name if rename else "")
        name = name.strip()
        if not ok or not name or (rename and name==self.name):
            return
        if name in self.lists:
            QMessageBox.information(self,"歌单","该名称已存在。")
            return
        if rename:
            items = [(name if k==self.name else k,v) for k,v in self.lists.items()]
            self.lists.clear()
            self.lists.update(items)
            if self.c["active"]==self.name:
                self.c["active"]=name
        else:
            self.lists[name]=[]
        self.name=name
        self.refresh()
        self.mix.desk.save_scene()

    def remove_list(self):
        if self.name in (ORIGINAL,LOCAL) or len(self.lists)<=3:
            return
        if QMessageBox.question(self,"删除歌单",f"删除「{self.name}」？音频文件会保留。") == QMessageBox.StandardButton.Yes:
            del self.lists[self.name]
            if self.name == self.c["active"]:
                fallback = next(n for n in self.lists if n not in (ORIGINAL,LOCAL))
                self.mix.select(fallback,0,False)
            self.name=self.c["active"]
            self.refresh()
            self.mix.desk.save_scene()

    def reorder_lists(self,*args):
        order = [self.nav.item(i).text() for i in range(self.nav.count())]
        items = [(n,self.lists[n]) for n in order]
        self.lists.clear()
        self.lists.update(items)
        self.mix.desk.save_scene()

    def reorder(self,*args):
        paths = [self.tracks.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.tracks.count())]
        old = self.mix.current()
        self.lists[self.name][:] = paths
        if self.name==self.c["active"] and old in paths:
            self.c["index"]=paths.index(old)
        self.mark()
        self.mix.desk.save_scene()

    def selected(self):
        return [self.lists[self.name][i] for i in sorted(self.tracks.row(item) for item in self.tracks.selectedItems())]

    def append(self, name, paths):
        items = self.lists[name]
        items.extend(p for p in paths if p not in items)
        self.mix.desk.save_scene()

    def copy_tracks(self):
        target = self.target.currentText()
        paths = self.selected()
        if not paths:
            self.status.setText("请先选择曲目")
            return
        self.append(target,paths)
        self.nav.setCurrentRow(list(self.lists).index(target))

    def import_files(self):
        paths = QFileDialog.getOpenFileNames(self,"导入音频","",AUDIO)[0]
        if paths:
            self.append(LOCAL,paths)
            if self.name!=LOCAL:
                self.append(self.name,paths)
            self.browse(self.name)

    def remove_tracks(self):
        paths = self.lists[self.name]
        removed = set(self.selected())
        current = self.mix.current()
        paths[:] = [p for p in paths if p not in removed]
        if self.name==self.c["active"]:
            if current in paths:
                self.c["index"]=paths.index(current)
            else:
                self.mix.select(self.name,min(self.c["index"],max(len(paths)-1,0)),self.mix.playing)
        self.browse(self.name)
        self.mix.desk.save_scene()

    def play_item(self,item):
        self.mix.select(self.name,self.tracks.row(item))

    def toggle(self):
        if self.name!=self.c["active"] and self.lists[self.name] and not self.mix.playing:
            self.mix.select(self.name,max(0,self.tracks.currentRow()))
        else:
            self.mix.toggle_play()

    def seek(self,position):
        if "music" in self.mix.players and self.mix.current()==self.mix.sources.get("music"):
            self.mix.players["music"][0].setPosition(position)
            self.mix.remember()

    def update_player(self,status):
        self.status.setToolTip(status)
        self.status.setText(self.status.fontMetrics().elidedText(status, Qt.TextElideMode.ElideRight, 225))
        self.play.setText("暂停" if self.mix.playing else "播放")
        path = self.mix.current()
        if (self.c["active"],path)!=self.last_played:
            self.mark()
        self.now.setText(self.now.fontMetrics().elidedText(
            Path(path).stem if path else "双击曲目播放", Qt.TextElideMode.ElideRight,300))
        if not self.progress.isSliderDown():
            player = self.mix.players["music"][0] if path and path==self.mix.sources.get("music") else None
            total = player.duration() if player else 0
            position = player.position() if player else self.mix.resume
            with QSignalBlocker(self.progress):
                self.progress.setRange(0,max(total,position))
                self.progress.setValue(position)
                self.progress.setEnabled(bool(total and player.isSeekable()))
            self.time.setText(f"{clock(position)} / {clock(total)}")

    def switch(self):
        index=1-self.stack.currentIndex()
        self.stack.setCurrentIndex(index)
        self.more.setText("返回播放列表" if index else "环境与音频设置")


    def exclusions(self):
        from desktop_audio import CoreAudio
        dialog = PanelDialog(self.desk, "暂停检测 · 排除程序")
        dialog.setParent(self, dialog.windowFlags())
        dialog.setMinimumWidth(420)
        recent = self.mix.gate.recent
        if recent:
            text = QLabel("最近触发暂停的程序 · " + Path(recent).name)
            text.setToolTip(recent)
            dialog.body.addWidget(text)
        apps = QListWidget()
        dialog.body.addWidget(apps)
        known = set(self.c.get("excluded_apps", []))
        paths = set(known)
        if recent:
            paths.add(recent)
        try:
            audio = CoreAudio()
            try:
                paths.update(k for k in audio.programs("") if not k.startswith("pid:"))
            finally:
                audio.close()
        except OSError:
            pass

        def add(path, checked):
            item = QListWidgetItem(Path(path).name)
            item.setToolTip(path)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            apps.addItem(item)

        for key in sorted(paths, key=lambda p: (p != recent, p)):
            add(key, key in known)

        def browse():
            path = QFileDialog.getOpenFileName(dialog, "选择忽略的程序", "", "程序 (*.exe)")[0]
            if path:
                key = str(Path(path)).casefold()
                for i in range(apps.count()):
                    if apps.item(i).data(Qt.ItemDataRole.UserRole) == key:
                        apps.item(i).setCheckState(Qt.CheckState.Checked)
                        return
                add(key, True)

        row = QHBoxLayout()
        button(row, "选择其他程序", browse)
        row.addStretch()
        button(row, "取消", dialog.reject)
        button(row, "保存", dialog.accept)
        dialog.body.addLayout(row)
        if dialog.exec():
            self.mix.set("excluded_apps", [apps.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(apps.count()) if apps.item(i).checkState() == Qt.CheckState.Checked])
        dialog.deleteLater()

    def settings(self):
        self.desk = self.mix.desk
        c = self.c
        d = QWidget()
        self.stack.addWidget(d)
        form = QFormLayout(d)
        form.setVerticalSpacing(9)
        def combo(key, items):
            widget = PanelCombo()
            widget.addItems(items)
            widget.setCurrentText(c[key])
            widget.currentTextChanged.connect(lambda v: self.mix.set(key, v))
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
                    self.mix.message = ""
                    self.mix.set(key, path)
                    show()
            def clear():
                self.mix.set(key, "")
                show()
            show()
            row.addWidget(label)
            button(row, "选择", choose)
            button(row, "清除", clear)
            form.addRow(title, row)

        file_row("video", "循环背景", "视频 (*.webm *.mp4)")
        form.addRow("天气", combo("weather", ["原景", "细雨", "飘雪", "浮尘"]))
        file_row("ambient", "环境音", AUDIO)
        self.mix.ensure_outputs()
        self.mix.output_box = PanelCombo()
        self.mix.output_box.setFixedWidth(410)
        self.mix.refresh_outputs()
        self.mix.output_box.activated.connect(self.mix.select_output)
        form.addRow("音频输出", self.mix.output_box)
        self.levels = [Volume(self.mix,*pair) for pair in VOLUMES[1:]]
        for level in self.levels:
            form.addRow(level)
        for pair in ((("duck","台词期间压低音乐"),("other","其他程序出声时暂停")),
                     (("autoplay","启动时播放"),("pause_full","全屏暂停声音"))):
            row = QHBoxLayout()
            for key, name in pair:
                check = QCheckBox(name)
                check.setChecked(c[key])
                check.toggled.connect(lambda on, k=key: self.mix.set(k,on))
                row.addWidget(check)
            form.addRow(row)
        row = QHBoxLayout()
        button(row,"暂停检测 · 排除程序",self.exclusions)
        button(row,"UTTU 曲库 ↗",lambda: QDesktopServices.openUrl(QUrl("https://uttu.merui.net/music/list/")))
        form.addRow(row)
