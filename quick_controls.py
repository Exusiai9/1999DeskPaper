"""Tray shortcuts and portrait editor."""
from PySide6.QtCore import Qt, QTimer, QSignalBlocker
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import (QWidget, QWidgetAction, QHBoxLayout, QLabel, QPushButton,
    QSlider, QSpinBox, QCheckBox, QFormLayout, QApplication)
from library import PanelCombo, PanelDialog

VOLUMES = (("music","音乐"), ("voice","台词"), ("environment","环境"))


class Volume(QWidget):
    def __init__(self, mix, key, name):
        super().__init__()
        self.mix, self.key, self.name = mix, key, name
        row = QHBoxLayout(self)
        row.setContentsMargins(9, 2, 9, 2)
        self.button = QPushButton()
        self.button.setFixedWidth(65)
        self.button.setToolTip("静音 / 恢复")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setMinimumWidth(115)
        self.slider.setAccessibleName(name)
        self.readout = QLabel()
        self.readout.setFixedWidth(45)
        row.addWidget(self.button)
        row.addWidget(self.slider, 1)
        row.addWidget(self.readout)
        self.sync()
        self.slider.valueChanged.connect(self.change)
        self.button.clicked.connect(self.mute)

    def sync(self):
        value = self.mix.cfg[self.key]
        with QSignalBlocker(self.slider):
            self.slider.setValue(value)
        self.readout.setText(f"{value}%")
        self.button.setText(("♪ " if value else "× ") + self.name)

    def change(self, value):
        self.mix.volume(self.key, value)
        self.sync()

    def mute(self):
        value = self.slider.value()
        if value:
            self.mix.cfg[self.key + "_restore"] = value
        self.slider.setValue(0 if value else self.mix.cfg.get(self.key + "_restore", 50))


def shortcuts(desk, menu):
    mix = desk.atmosphere
    menu.setStyleSheet("""
        QMenu {background:#211e1b; color:#eee4cf; padding:6px; border:1px solid #72604a}
        QMenu::item {padding:5px 18px 5px 28px}
        QMenu::item:selected {background:#504436}
        QMenu::separator {height:1px;background:#53473a;margin:5px 8px}
        QLabel, QPushButton {color:#eadcc3}
        QPushButton {background:#39322a;border:0;border-radius:4px;padding:5px}
        QPushButton:hover {background:#64523d}
        QSlider::groove:horizontal {height:4px;background:#52483d}
        QSlider::sub-page:horizontal {background:#cfa96e}
        QSlider::handle:horizontal {width:12px;margin:-4px 0;border-radius:6px;background:#ffe1a8}
    """)
    def embed(widget):
        action = QWidgetAction(menu)
        action.setDefaultWidget(widget)
        menu.addAction(action)

    levels = [Volume(mix, *pair) for pair in VOLUMES]
    for level in levels:
        embed(level)
    bar = QWidget()
    row = QHBoxLayout(bar)
    row.setContentsMargins(9, 4, 9, 4)
    def button(title, callback):
        b = QPushButton(title)
        b.clicked.connect(lambda: (callback(), refresh()))
        row.addWidget(b)
        return b
    button("上一首", lambda: mix.skip(-1))
    play = button("播放", mix.toggle_play)
    button("下一首", lambda: mix.skip(1))
    embed(bar)
    menu.addAction("播放列表与氛围制造机", mix.dialog)
    menu.addSeparator()
    adjust = menu.addAction("调节人物…", desk.adjust_framing)
    toggles = {}
    for key, name in (("character_topmost","人物置顶"), ("click_through","鼠标穿透"),
                      ("character_hidden","隐藏人物")):
        action = menu.addAction(name)
        action.setCheckable(True)
        action.triggered.connect(lambda checked, k=key: desk.display_option(k, checked))
        toggles[key] = action
    talk = menu.addAction("随机台词", lambda: desk.interact_at(None, None))
    move = menu.addAction("随机动作", desk.ambient_motion)
    mute = menu.addAction("台词仅显示字幕")
    mute.setCheckable(True)
    mute.triggered.connect(lambda checked: desk.set_motion("voice_muted", checked))
    pause = menu.addAction("暂停动态壁纸")
    pause.setCheckable(True)
    pause.triggered.connect(lambda checked: desk.set_motion("manual_pause", checked))
    menu.addSeparator()
    menu.addAction("设置…", desk.open_audio_settings)

    def refresh():
        for level in levels:
            level.sync()
        play.setText("暂停" if mix.playing else "播放")
        for key, action in toggles.items():
            action.setChecked(bool(desk.state.get(key)))
        pause.setChecked(desk.motion["manual_pause"])
        mute.setChecked(desk.motion["voice_muted"])
        for action in (adjust, talk, move):
            action.setEnabled(bool(desk.current_stem() and not desk.state.get("character_hidden")))
    menu.aboutToShow.connect(refresh)


class DragSurface(QWidget):
    """Temporary editing surface. Normal wallpaper windows stay input-transparent."""
    origin = None

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor(0, 0, 0, 2))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.globalPosition()
            self.base = [self.controls[k].value() for k in ("x","y")]

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            delta = event.globalPosition() - self.origin
            self.controls["x"].setValue(round(self.base[0] + delta.x()*100/self.full_size.width()))
            self.controls["y"].setValue(round(self.base[1] + delta.y()*100/self.full_size.height()))

    def mouseReleaseEvent(self, event):
        self.origin = None

    def wheelEvent(self, event):
        spin = self.controls["scale"]
        spin.setValue(spin.value() + round(event.angleDelta().y()/40))


def adjust(desk):
    stem = desk.current_stem()
    if not stem:
        return
    d = PanelDialog(desk, "调节人物")
    d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    form = QFormLayout()
    d.body.addLayout(form)
    controls, defaults, sliders = {}, {}, {}
    keys = ("framing", "second_framing")
    drafts = [dict(desk.state.get(key, {}).get(stem, {})) for key in keys]
    picker = PanelCombo()
    picker.addItems(["主屏","副屏"])
    if desk.second:
        form.addRow("调整屏幕", picker)
    else:
        picker.hide()
    timer = QTimer(d)
    timer.setSingleShot(True)
    timer.setInterval(25)
    flags = {}
    def preview():
        desk.framing_preview = (stem, {k:w.value() for k,w in controls.items()})
        desk.pin_preview = flags["character_topmost"].isChecked()
        desk.update_stage()

    timer.timeout.connect(preview)
    def schedule():
        if not timer.isActive():
            timer.start()

    for k, name, low, high, default in (
            ("x","水平位置",-45,45,0), ("y","垂直位置",-55,55,0),
            ("scale","缩放",50,200,100), ("opacity","不透明度",0,100,100)):
        defaults[k] = default
        row = QHBoxLayout()
        slider = sliders[k] = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimumWidth(205)
        spin = controls[k] = QSpinBox()
        spin.setSuffix("%")
        spin.setFixedWidth(100)
        spin.setKeyboardTracking(False)
        for w in (slider,spin):
            w.setAccessibleName(name)
            w.setRange(low,high)
            w.setValue(drafts[0].get(k,default))
            row.addWidget(w)
        slider.valueChanged.connect(spin.setValue)
        spin.valueChanged.connect(slider.setValue)
        spin.valueChanged.connect(schedule)
        form.addRow(name,row)

    row = QHBoxLayout()
    for k, label in (("character_topmost","人物置顶"),("click_through","鼠标穿透")):
        box = flags[k] = QCheckBox(label)
        box.setChecked(bool(desk.state.get(k)))
        box.toggled.connect(schedule)
        row.addWidget(box)
    form.addRow(row)
    drag = QPushButton("拖动定位 · 滚轮缩放")
    drag.setCheckable(True)
    drag.setAutoDefault(False)
    form.addRow(drag)
    surface = DragSurface(d, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
    surface.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    surface.setStyleSheet("background:transparent;")
    surface.setCursor(Qt.CursorShape.SizeAllCursor)
    surface.controls = controls
    def place(on):
        if on:
            screen = desk.second if desk.edit_secondary else desk
            if not screen:
                drag.setChecked(False)
                return
            surface.setGeometry(screen.desktop_screen.availableGeometry())
            surface.full_size = screen.desktop_screen.geometry().size()
            # Leave the dialog accessible even when Windows raises the tool window.
            from PySide6.QtGui import QRegion
            surface.setMask(QRegion(surface.rect()).subtracted(QRegion(
                d.frameGeometry().translated(-surface.geometry().topLeft()))))
        surface.setVisible(on)
        drag.setText("拖动定位中 · 滚轮缩放 · 点击停止" if on else "拖动定位 · 滚轮缩放")
    drag.toggled.connect(place)
    def switch(index):
        drafts[int(desk.edit_secondary)] = {k:w.value() for k,w in controls.items()}
        desk.edit_secondary = bool(index)
        for k,w in controls.items():
            w.setValue(drafts[index].get(k, defaults[k]))
        place(drag.isChecked())
        schedule()
    picker.currentIndexChanged.connect(switch)
    row = QHBoxLayout()
    for name, fn in (("居中",lambda: (controls["x"].setValue(0),controls["y"].setValue(0))),
                     ("恢复默认",lambda: [controls[k].setValue(v) for k,v in defaults.items()]),
                     ("取消",d.reject),("完成",d.accept)):
        b = QPushButton(name)
        b.setAutoDefault(False)
        b.clicked.connect(fn)
        row.addWidget(b)
    form.addRow(row)
    d.adjustSize()
    area = desk.menu.screen().availableGeometry()
    d.move(max(area.left(),area.right()-d.width()-28), area.center().y()-d.height()//2)
    from PySide6.QtCore import QObject, QEvent
    class Follow(QObject):
        def eventFilter(self, obj, event):
            if drag.isChecked() and event.type() in (QEvent.Type.Move, QEvent.Type.Resize):
                place(True)
            return False
    follow = Follow(d)
    d.installEventFilter(follow)
    QTimer.singleShot(0, d, lambda: drag.setChecked(True))
    accepted = d.exec()
    surface.hide()
    timer.stop()
    drafts[int(desk.edit_secondary)] = {k:w.value() for k,w in controls.items()}
    desk.edit_secondary = False
    desk.framing_preview = None
    desk.pin_preview = None
    if accepted:
        for k,w in flags.items():
            desk.state[k] = w.isChecked()
        for key, draft in zip(keys,drafts):
            if draft:
                desk.state.setdefault(key,{})[stem] = draft
        desk.save_scene()
    else:
        desk.update_stage()
    d.deleteLater()
