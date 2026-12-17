"""Silent motion previews. A preview never changes the running desktop."""
from hashlib import sha256
from pathlib import Path
from threading import Event
from time import monotonic

from PySide6.QtCore import Qt, QTimer, QUrl, QRectF
from PySide6.QtGui import QPainter, QColor, QImage
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QListWidget, QListWidgetItem, QFileDialog)

import reels
from library import PanelDialog, submit

# https://www.desktophut.com/reverse-1999-game-live-wallpaper
COMMUNITY = "https://media.desktophut.com/files/Hjdw5vxf4tJ2TPJ_Reverse%201999%20Game%20Live%20Wallpaper.mp4"
TRAILER = "https://media.desktophut.com/previews/reverse-1999-game-live-wallpaper-player.mp4"


class Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(520, 280)
        self.frame = QImage()
        self.scene = None
        self.clock = QTimer(self)
        self.clock.setInterval(50)
        self.clock.timeout.connect(self.update)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor("#110f0d"))
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            image = self.scene.base if self.scene else self.frame
            if image.isNull():
                return
            size = image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            rect = QRectF(0, 0, size.width(), size.height())
            rect.moveCenter(QRectF(self.rect()).center())
            if self.scene:
                self.scene.paint(p, rect, monotonic() % reels.SECONDS / reels.SECONDS)
            else:
                p.drawImage(rect, image)


class ReelLibrary(PanelDialog):
    def __init__(self, desk):
        super().__init__(desk, "动态壁纸")
        self.desk = desk
        self.folder = desk.store / "reels"
        self.config = desk.atmosphere.cfg
        self.serial = 0
        self.cancel = None
        self.current_path = None
        self.resize(890, 506)
        self.list = QListWidget()
        self.list.setFixedWidth(202)
        self.list.setStyleSheet("""
            QListWidget { border:1px solid #594332; outline:none; background:#191613; }
            QListWidget::item { padding:12px 8px; border-bottom:1px solid #352c25; }
            QListWidget::item:selected { background:#483325; color:#ffe2ab; border-left:2px solid #dba060; }
            QListWidget::item:hover:!selected { background:#332820; }
        """)
        line = QHBoxLayout()
        self.address = QLineEdit()
        self.address.setPlaceholderText("粘贴 HTTPS 视频直链（WebM / MP4）")
        self.address.returnPressed.connect(self.online)
        line.addWidget(self.address, 1)
        def button(row, title, action):
            b = QPushButton(title)
            b.setAutoDefault(False)
            b.clicked.connect(action)
            row.addWidget(b)
            return b
        self.stream = button(line, "在线预览", self.online)
        self.local = button(line, "导入视频", self.choose)
        self.body.addLayout(line)
        content = QHBoxLayout()
        content.addWidget(self.list)
        self.preview = Preview()
        content.addWidget(self.preview, 1)
        self.body.addLayout(content, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setObjectName("panelStatus")
        self.body.addWidget(self.status)
        bottom = QHBoxLayout()
        self.restore = button(bottom, "恢复图片", lambda: self.apply(None))
        bottom.addStretch()
        self.save = button(bottom, "下载", self.prepare)
        self.use = button(bottom, "设为壁纸", lambda: self.apply(self.current_path))
        self.body.addLayout(bottom)
        self.player = QMediaPlayer(self)
        self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        self.sink.videoFrameChanged.connect(self.on_frame)
        self.player.errorOccurred.connect(self.failed)
        self.finished.connect(self.cleanup)
        self.progress_timer = QTimer(self)
        self.progress_timer.setInterval(200)
        self.progress_timer.timeout.connect(self.update_progress)
        for key, (name, _) in reels.SCENES.items():
            self.item(name, key)
        self.community_index = self.item("社区 · Reverse 1999", COMMUNITY)
        for path in self.config.get("video_library", []):
            if Path(path).is_file() and Path(path) != self.network_file(COMMUNITY):
                self.item(Path(path).stem, path)
        current = self.config["video"]
        if current and Path(current).is_file():
            key = Path(current).stem if Path(current).parent == self.folder else ""
            if key in reels.SCENES:
                index = list(reels.SCENES).index(key)
            elif Path(current) == self.network_file(COMMUNITY):
                index = self.community_index
            else:
                index = self.item(Path(current).stem, current)
        else:
            index = 0
        self.list.currentRowChanged.connect(self.select)
        self.list.setCurrentRow(index)

    def network_file(self, url):
        return self.folder / ("网络视频-" + sha256(url.encode()).hexdigest()[:14] + ".webm")

    def item(self, title, value):
        role = Qt.ItemDataRole.UserRole
        for i in range(self.list.count()):
            if self.list.item(i).data(role) == value:
                return i
        item = QListWidgetItem(title)
        item.setData(role, value)
        item.setToolTip(title)
        self.list.addItem(item)
        return self.list.count()-1

    def cleanup(self, *_):
        self.serial += 1
        if self.cancel:
            self.cancel.set()
        self.progress_timer.stop()
        self.preview.clock.stop()
        self.player.stop()
        self.player.setSource(QUrl())

    def on_frame(self, frame):
        if frame.isValid() and not self.player.source().isEmpty() and not self.preview.scene:
            self.preview.frame = frame.toImage()
            self.preview.update()
            if self.current_path:
                self.use.setEnabled(True)

    def failed(self, *_):
        if not self.player.source().isEmpty():
            self.status.setText("视频预览失败 · " + self.player.errorString())
            self.use.setEnabled(False)

    def play(self, url):
        self.preview.scene = None
        self.preview.clock.stop()
        self.player.setSource(url)
        self.player.play()

    def select(self, row):
        if row < 0:
            return
        self.cleanup()
        serial = self.serial
        self.preview.frame = QImage()
        self.preview.scene = None
        self.preview.update()
        self.current_path = None
        self.use.setEnabled(False)
        self.save.setEnabled(False)
        self.key = self.list.item(row).data(Qt.ItemDataRole.UserRole)
        key = self.key
        if key in reels.SCENES:
            self.dest = self.folder / (key + ".webm")
            self.save.setText("生成视频")
            if self.dest.is_file():
                self.ready(self.dest)
                return
            self.status.setText("正在载入 UTTU 箱中原图…")
            def loaded(scene, error):
                if serial != self.serial:
                    return
                if error:
                    self.status.setText("原图加载失败 · " + error)
                    return
                self.preview.scene = scene
                self.preview.clock.start()
                self.status.setText("UTTU 原图 · 实时效果预览 · 生成后可离线使用")
                self.save.setEnabled(True)
            assets, folder = self.desk.backgrounds, self.folder
            submit(lambda: reels.source(key, assets, folder), loaded)
        elif key.startswith("https://"):
            self.dest = self.network_file(key)
            self.save.setText("下载视频")
            if self.dest.is_file():
                self.ready(self.dest)
                return
            self.status.setText("DesktopHut · 社区作品 · 下载 1080p 视频" if key == COMMUNITY
                                else "在线预览 · " + QUrl(key).host())
            self.save.setEnabled(True)
            self.play(QUrl(TRAILER if key == COMMUNITY else key))
        else:
            self.save.setText("已在本地")
            self.ready(Path(key))

    def online(self):
        if self.cancel:
            return
        url = QUrl(self.address.text().strip())
        if not url.isValid() or url.scheme() != "https" or not url.host() or url.userInfo():
            self.status.setText("请输入 HTTPS 视频文件地址，不支持网页或播放列表。")
            return
        idx = self.item(url.fileName() or url.host(), url.toString())
        if idx == self.list.currentRow():
            self.select(idx)
        else:
            self.list.setCurrentRow(idx)

    def choose(self):
        file, _ = QFileDialog.getOpenFileName(self,"导入视频","","视频 (*.webm *.mp4)")
        if file:
            self.list.setCurrentRow(self.item(Path(file).stem, file))

    def ready(self, path):
        self.current_path = str(path)
        self.save.setEnabled(False)
        self.save.setText("已在本地")
        label = "箱中原图 · 本地生成 · 12 秒循环" if self.key in reels.SCENES else path.name
        if self.key == COMMUNITY:
            label = "DesktopHut · Reverse 1999"
        self.status.setText(label + ("    ·    正在使用" if self.current_path == self.config["video"] else ""))
        self.play(QUrl.fromLocalFile(str(path)))

    def update_progress(self):
        percent = self.progress[0]
        self.status.setText("正在转换为 WebM…" if percent is None else
                            f"正在下载或编码视频…  {percent}%")

    def prepare(self):
        if self.cancel:
            self.cancel.set()
            return
        token = self.cancel = Event()
        progress = self.progress = [0]
        dest, key, scene, serial = self.dest, self.key, self.preview.scene, self.serial
        self.save.setText("取消")
        self.progress_timer.start()
        for widget in (self.list, self.local, self.stream, self.address, self.restore):
            widget.setEnabled(False)
        def build():
            if scene:
                return reels.encode(scene, dest, token, progress)
            return reels.download(key, dest, token, progress)
        def finished(path, error):
            if serial != self.serial:
                return
            self.cancel = None
            self.progress_timer.stop()
            for widget in (self.list, self.local, self.stream, self.address, self.restore):
                widget.setEnabled(True)
            if error:
                self.status.setText(error)
                self.save.setText("重试")
                return
            if not scene and (key != COMMUNITY or path.suffix != ".webm"):
                self.remember(str(path))
                self.desk.save_scene()
            self.ready(path)
        submit(build, finished)

    def remember(self, path):
        files = self.config.setdefault("video_library", [])
        if path not in files:
            files.append(path)

    def apply(self, path):
        if path:
            if self.key not in reels.SCENES and self.key != COMMUNITY:
                self.remember(path)
            self.desk.state["show_wallpaper"] = True
        self.config["video"] = path or ""
        self.desk.save_scene()
        self.accept()
