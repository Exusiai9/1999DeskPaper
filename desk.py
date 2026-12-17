import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
from time import monotonic
from desktop_motion import DesktopMotion
from atmosphere import Atmosphere
import desk_diagnostics as diagnostics
import sys
import winreg

from PySide6.QtCore import (
    QByteArray, QEasingCurve, QEvent,
    QPoint, QPropertyAnimation, QSize, Qt, QStandardPaths, QThread, QTimer, QUrl, Slot,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QColor, QCursor, QFontDatabase, QIcon, QPainter, QPainterPath, QPen, QPixmap

from library import PanelDialog, ResourceLibrary, submit, PanelCombo
from audio_settings import AudioFollow, AudioSettings, mouth_options, expression_options
import uttu
import voice
import character_assets
import first_run
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QMenu, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSpinBox,
    QStyle, QSystemTrayIcon, QVBoxLayout, QWidget,
)

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
CHARACTERS = ASSETS / "characters"

# The bundled wallpaper starts in the project root and may later be moved into
# assets/backgrounds. Look in every plausible spot so either layout works.
BACKGROUND_NAMES = ("0xiangzinei.webp", "default-background.webp")
BACKGROUND_SPOTS = (
    ROOT,
    ASSETS,
    ASSETS / "backgrounds",
    ASSETS / "backgrounds" / "backgrounds" / "1_0",
    ASSETS / "backgrounds" / "1_0",
)


def find_default_background():
    for folder in BACKGROUND_SPOTS:
        for name in BACKGROUND_NAMES:
            candidate = folder / name
            if candidate.is_file():
                return candidate
    return ROOT / BACKGROUND_NAMES[0]
APP_ICON = ASSETS / "1999desk.ico"
STARTUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_NAME = "1999DeskPaper"


def first_run_mark():
    """Where the "first launch finished" flag lives.

    Resolved lazily: the app name is set after this module is imported, so the
    standard location is only meaningful once QApplication is configured.
    """
    store = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppLocalDataLocation))
    return store / "first-run.done"
MODELS = {
    "默认": ("marsha", "312701"),
    "我曾如此宣誓——": ("marsha_insight2", "312702"),
    "不熄的怀抱": ("marsha_312703", "312703"),
    "告慰尘与惘": ("marsha_312704", "312704"),
    "其他 1": ("marsha", "526501"),
}

DEFAULT_MOTION_SETTINGS = {
    "parallax_enabled": True,
    "parallax_strength": 100,
    "breathe_enabled": True,
    "breathe_strength": 100,
    "look_at_enabled": True,
    "look_at_strength": 70,
    "idle_motion_interval": 50,
    "random_voice_interval": 0,
    "voice_muted": False,
    "edge_hover_enabled": True,
    "fullscreen_pause": True,
    "coverage_pause": True,
    "battery_saver": True,
}

RAIL_WIDTH = 246
DRAWER_WIDTH = 244
VARIANT_HEIGHT = 44

RAIL_STYLE = """
QWidget#desktopSettings {
    background: transparent;
}
QFrame#suitcaseRail {
    background: rgba(21, 18, 16, 238);
    border: 1px solid rgba(196, 152, 98, 135);
    border-top: 2px solid #d1985e;
    border-radius: 2px;
}
QWidget#railHeader {
    background: rgba(30, 26, 22, 220);
    border-bottom: 1px solid rgba(214, 174, 124, 48);
}
QLabel#railBrand {
    color: #cfa068;
    font-family: "PT Serif";
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 2px;
    background: transparent;
    padding: 0;
}
QPushButton#railTinyBtn {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 2px;
    color: #c2b09a;
    padding: 0;
    font-family: "PT Serif";
    font-size: 14px;
}
QPushButton#railTinyBtn:hover {
    background: rgba(214, 164, 104, 28);
    border-color: rgba(214, 164, 104, 88);
    color: #f6ead6;
}
QPushButton#railTinyBtn:checked {
    background: rgba(201, 109, 59, 64);
    border-color: #dca261;
    color: #ffebd2;
}
QWidget#railIdentity {
    background: rgba(28, 24, 21, 190);
    border-bottom: 1px solid rgba(214, 174, 124, 42);
}
QLabel#railAvatar {
    background: transparent;
    padding: 0;
}
QLabel#railCharName {
    color: #f6ecdb;
    font-family: "Noto Serif SC";
    font-size: 15px;
    font-weight: 600;
    background: transparent;
    padding: 0;
}
QLabel#railGarmentName {
    color: #b7a289;
    font-family: "Noto Serif SC";
    font-size: 11px;
    background: transparent;
    padding: 0;
}
QPushButton#railNavBtn {
    text-align: left;
    background: transparent;
    color: #efe3cf;
    border: 0;
    border-left: 2px solid transparent;
    border-bottom: 1px solid rgba(214, 174, 124, 24);
    border-radius: 0;
    padding: 10px 14px;
    font-family: "Noto Serif SC";
    font-size: 14px;
    font-weight: 500;
}
QPushButton#railNavBtn:disabled { color: #857867; }
QPushButton#railNavBtn:hover {
    background: rgba(66, 46, 33, 145);
    border-left: 2px solid #dca261;
    color: #fff4e3;
}
QPushButton#railNavBtn:checked {
    background: rgba(74, 48, 33, 175);
    border-left: 2px solid #e58344;
    color: #fff4e3;
}
QWidget#railQuickBar {
    background: rgba(16, 14, 12, 235);
    border-top: 1px solid rgba(214, 174, 124, 42);
}
QPushButton#railChip {
    background: rgba(34, 30, 27, 210);
    color: #a99885;
    border: 1px solid rgba(130, 104, 78, 90);
    border-radius: 2px;
    padding: 4px 2px;
    font-family: "Noto Serif SC";
    font-size: 11px;
    font-weight: 500;
}
QPushButton#railChip:hover {
    border-color: #d6a468;
    color: #f4e8d4;
}
QPushButton#railChip:checked {
    background: rgba(176, 86, 42, 130);
    border-color: #dca261;
    color: #fff3e2;
}
QPushButton#talkNowBtn {
    background: rgba(176, 86, 42, 165);
    color: #fff5e6;
    border: 1px solid #dca261;
    border-radius: 2px;
    padding: 7px 10px;
    font-family: "Noto Serif SC";
    font-size: 13px;
    font-weight: 600;
}
QPushButton#talkNowBtn:hover {
    background: rgba(208, 102, 48, 210);
}
QPushButton#motionChip {
    background: rgba(36, 31, 27, 220);
    color: #e4d5bf;
    border: 1px solid rgba(154, 120, 86, 105);
    border-radius: 2px;
    padding: 5px 6px;
    font-family: "Noto Serif SC";
    font-size: 12px;
}
QPushButton#motionChip:hover {
    background: rgba(82, 53, 35, 220);
    border-color: #dca261;
    color: #fff4e3;
}
"""

DRAWER_STYLE = """
QWidget#l2dDrawer, QWidget#l2dList, QScrollArea#l2dScroll {
    background: rgba(25, 21, 19, 245);
    border: 0;
}
QWidget#l2dDrawer {
    border-bottom: 1px solid rgba(214, 174, 124, 42);
}
QWidget#l2dDrawer QLabel, QWidget#l2dDrawer QPushButton {
    color: #f4ead9;
    font-family: "Noto Serif SC";
    font-size: 13px;
    font-weight: 500;
}
QWidget#l2dDrawer QLabel#l2dStatus { padding: 8px 14px; font-size: 12px; color: #c7b199; }
QWidget#l2dDrawer QPushButton#variantRow {
    text-align: left;
    background: transparent;
    border: 0;
    border-left: 2px solid transparent;
    border-radius: 0;
    border-bottom: 1px solid rgba(214, 174, 124, 24);
    padding: 0 14px;
}
QWidget#l2dDrawer QPushButton#variantRow:checked {
    background: rgba(84, 52, 34, 155);
    border-left: 2px solid #dca261;
}
QWidget#l2dDrawer QPushButton#variantRow:hover, QWidget#l2dDrawer QPushButton#variantRow:focus {
    background: rgba(62, 45, 34, 150);
}
QWidget#l2dDrawer QPushButton#l2dAdjust {
    text-align: right;
    background: rgba(19, 16, 14, 240);
    color: #cfa77b;
    border: 0;
    border-radius: 0;
    font-size: 12px;
    padding: 0 14px;
}
QWidget#l2dDrawer QPushButton#l2dAdjust:hover { color: #fff0db; background: rgba(52, 38, 28, 180); }
QWidget#l2dDrawer QScrollBar:vertical { background: #191513; width: 5px; margin: 0; }
QWidget#l2dDrawer QScrollBar::handle:vertical {
    background: #675546; min-height: 22px; border-radius: 2px;
}
QWidget#l2dDrawer QScrollBar::add-line:vertical,
QWidget#l2dDrawer QScrollBar::sub-line:vertical { height: 0; }
QWidget#l2dDrawer QScrollBar::add-page:vertical,
QWidget#l2dDrawer QScrollBar::sub-page:vertical { background: transparent; }
"""


PANEL_STYLE = """
QDialog, QWidget {
    background: #201c19;
    color: #f4ead9;
    font-family: "Noto Serif SC";
    font-size: 14px;
    font-weight: 500;
}
QDialog#uttuPopup { border: 1px solid #957354; }
QWidget#panelTitleBar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #392d23, stop:1 #251f1a);
    border-bottom: 1px solid #bd8654;
}
QLabel#panelTitle {
    background: transparent;
    font-size: 17px;
    padding: 0 12px;
}
QLabel#panelCount { color: #b6a692; }
QLabel#sectionMark { background: transparent; color: #dca261; padding-left: 16px; }
QLabel#motionValue { color: #e3b982; font-family: "PT Serif"; font-size: 16px; }
QSlider::groove:horizontal { background: #544236; height: 3px; }
QSlider::sub-page:horizontal { background: #d1985e; }
QSlider::handle:horizontal { background: #ffe6bc; width: 10px; margin: -5px 0; border: 1px solid #ad804e; }
QSlider::handle:horizontal:disabled, QSlider::sub-page:horizontal:disabled { background: #786550; }
QLabel#panelStatus { color: #edc4a0; }
QPushButton, QComboBox, QLineEdit, QSpinBox {
    background: #201c19;
    color: #ede5d8;
    border: 1px solid #70543e;
    border-radius: 2px;
    padding: 7px 12px;
    min-height: 21px;
    font-size: 15px;
    font-weight: 600;
}
QComboBox::drop-down { border: 0; background: transparent; width: 18px; }
QLineEdit { font-weight: 500; selection-background-color: #854323; }
QPushButton:pressed { background: #412a1e; border-color: #dca261; }
QPushButton:hover, QComboBox:hover, QLineEdit:focus, QSpinBox:focus,
QToolButton#resourceCard:hover, QToolButton#resourceCard:focus {
    border-color: #dca261;
    background: #332721;
}
QPushButton:disabled { color: #ab9e90; border-color: #70543e; background: #201c19; }
QPushButton#panelClose {
    padding: 0;
    border: 0;
    border-radius: 0;
    background: transparent;
    font-family: "PT Serif";
    font-size: 24px;
}
QPushButton#panelClose:hover { background: #583224; }
QComboBox QAbstractItemView {
    selection-background-color: #67402c;
    border: 1px solid #675143;
}
QToolButton#resourceCard {
    background: #2a241f;
    border: 1px solid #70543e;
    border-radius: 2px;
    padding: 5px;
}
QToolButton#resourceCard[selected="true"], QToolButton#resourceCard:checked {
    border-color: #dca261;
    background: #463324;
}
QScrollArea { border: 0; }
QScrollBar:vertical { background: #201c19; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #615349; min-height: 22px; border-radius: 3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""


def interface_styles():
    families = QFontDatabase.families()
    chinese = "Noto Serif SC" if "Noto Serif SC" in families else "SimSun"
    serif = "PT Serif"
    if serif not in families:
        font_id = QFontDatabase.addApplicationFont(str(ASSETS / "fonts" / "PTSerif-Regular.ttf"))
        available = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        serif = available[0] if available else "Georgia"
    return tuple(style.replace("Noto Serif SC", chinese).replace("PT Serif", serif)
                 for style in (DRAWER_STYLE, PANEL_STYLE, RAIL_STYLE))


ICON_PATHS = {
    "wallpaper": '<rect x="3.5" y="5" width="17" height="14" rx="1.5"/>'
                 '<path d="m4 16 5-5 3.5 3.5 2.5-2.5 5 5"/><circle cx="15.5" cy="9" r="1"/>',
    "people": '<circle cx="12" cy="8" r="3"/><path d="M5 20c0-4 3-6 7-6s7 2 7 6Z"/>',
    "l2d": '<path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z"/>'
           '<circle cx="12" cy="12" r="2.4"/>',
    "record": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.6"/><path d="M6 12a6 6 0 0 1 6-6"/>',
    "interact": '<path d="M12 3l1.8 4.8L19 9.5l-5.2 1.7L12 16l-1.8-4.8L5 9.5l5.2-1.7Z"/>'
                '<path d="M18.5 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8Z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    "pin": '<path d="M9 4h6l-1 6 3 3v1H7v-1l3-3-1-6Z"/><path d="M12 14v6"/>',
    "open": '<path d="m14.5 5.5-6.5 6.5 6.5 6.5"/>',
    "close": '<path d="m9.5 5.5 6.5 6.5-6.5 6.5"/>',
}


def pin_above_desktop(menu):
    """Place the non-activating toolbar immediately above Explorer's icon layer."""
    user = C.WinDLL("user32")
    user.FindWindowExW.argtypes = (W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR)
    user.FindWindowExW.restype = W.HWND
    user.GetWindow.argtypes = (W.HWND, W.UINT)
    user.GetWindow.restype = W.HWND
    user.SetWindowPos.argtypes = (W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT)
    hwnd = int(menu.winId())
    for kind in ("Progman", "WorkerW"):
        host = None
        while True:
            host = user.FindWindowExW(None, host, kind, None)
            if not host:
                break
            if not user.FindWindowExW(host, None, "SHELLDLL_DefView", None):
                continue
            above = user.GetWindow(host, 3)  # GW_HWNDPREV
            if above != hwnd:
                # Preserve size, position, activation and owner order.
                user.SetWindowPos(hwnd, above, 0, 0, 0, 0, 0x0013 | 0x0200)
            return


def menu_icon(name):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="44" height="44" '
           f'viewBox="0 0 24 24" fill="none" stroke="#efd6b8" stroke-width="1.5" '
           f'stroke-linecap="round" stroke-linejoin="round">{ICON_PATHS[name]}</svg>')
    image = QPixmap()
    image.loadFromData(QByteArray(svg.encode()), "SVG")
    return QIcon(image)


def variant_pixmap(path, diameter=56, *, ring=False):
    source = QPixmap(str(path))
    if source.isNull():
        return QPixmap()
    source = source.scaled(diameter, diameter, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                           Qt.TransformationMode.SmoothTransformation)
    portrait = QPixmap(diameter, diameter)
    portrait.fill(Qt.GlobalColor.transparent)
    painter = QPainter(portrait)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    circle = QPainterPath()
    inset = 1.5 if ring else 0.0
    circle.addEllipse(inset, inset, diameter - inset * 2, diameter - inset * 2)
    painter.setClipPath(circle)
    painter.drawPixmap((diameter - source.width()) // 2, (diameter - source.height()) // 2, source)
    if ring:
        painter.setClipping(False)
        painter.setPen(QPen(QColor(214, 164, 104, 185), 1.4))
        painter.drawEllipse(1, 1, diameter - 2, diameter - 2)
    painter.end()
    return portrait


def variant_icon(path):
    portrait = variant_pixmap(path, 56)
    return QIcon() if portrait.isNull() else QIcon(portrait)


class DragSpinBox(QSpinBox):
    PIXELS_PER_STEP = 4

    def __init__(self):
        super().__init__()
        self.drag_origin = None
        self.dragging = False
        self.lineEdit().installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self.lineEdit():
            kind = event.type()
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self.drag_origin = (event.globalPosition().x(), self.value())
            elif kind == QEvent.Type.MouseMove and self.drag_origin is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    start, value = self.drag_origin
                    steps = int((event.globalPosition().x() - start) / self.PIXELS_PER_STEP)
                    if steps or self.dragging:
                        if not self.dragging:
                            self.dragging = True
                            watched.setCursor(Qt.CursorShape.SizeHorCursor)
                        watched.deselect()
                        self.setValue(value + steps * self.singleStep())
                        return True
                else:
                    self.finish_drag(watched)
            elif kind in (QEvent.Type.MouseButtonRelease, QEvent.Type.UngrabMouse,
                          QEvent.Type.FocusOut):
                self.finish_drag(watched)
        return super().eventFilter(watched, event)

    def finish_drag(self, editor):
        if self.dragging:
            editor.unsetCursor()
        self.drag_origin = None
        self.dragging = False


def set_app_user_model_id(app_id="1999Desk.Paper"):
    """Give the process its own taskbar identity so Windows shows our icon
    instead of grouping it under the Python interpreter."""
    try:
        shell32 = C.WinDLL("shell32", use_last_error=True)
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = (W.LPCWSTR,)
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = C.c_long
        shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except (AttributeError, OSError):
        pass


def acquire_single_instance(name="1999Desk.SingleInstance"):
    """Claim the single-instance slot.

    Returns (server, None) when this process is the first instance, or
    (None, socket) when another instance already owns the slot (the socket has
    already been told to bring the existing window forward).
    """
    # Retry briefly: a sibling launched at the same moment may still be binding.
    for attempt in range(6):
        probe = QLocalSocket()
        probe.connectToServer(name)
        if probe.waitForConnected(300):
            probe.write(b"activate")
            probe.flush()
            probe.waitForBytesWritten(300)
            probe.disconnectFromServer()
            return None, probe
        server = QLocalServer()
        if server.listen(name):
            return server, None
        # listen failed: either a live server owns it, or a stale file exists.
        if attempt == 0:
            QLocalServer.removeServer(name)
        QThread.msleep(120)
    return None, None


def current_virtual_desktop():
    key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as desktops:
            return winreg.QueryValueEx(desktops, "CurrentVirtualDesktop")[0]
    except OSError:
        return None


def desktop_host(*, create=True):
    user = C.WinDLL("user32", use_last_error=True)
    user.FindWindowW.argtypes = (W.LPCWSTR, W.LPCWSTR)
    user.FindWindowW.restype = W.HWND
    user.FindWindowExW.argtypes = (W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR)
    user.FindWindowExW.restype = W.HWND
    user.SendMessageTimeoutW.argtypes = (
        W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, C.c_void_p,
    )
    progman = user.FindWindowW("Progman", None)
    if not progman:
        return None
    if create:
        user.SendMessageTimeoutW(progman, 0x052C, 0, 0, 2, 1000, None)
    if user.FindWindowExW(progman, None, "SHELLDLL_DefView", None):
        child = user.FindWindowExW(progman, None, "WorkerW", None)
        if child:
            return child
    window = None
    while True:
        window = user.FindWindowExW(None, window, None, None)
        if not window:
            return None
        if user.FindWindowExW(window, None, "SHELLDLL_DefView", None):
            return user.FindWindowExW(None, window, "WorkerW", None)


def attach_to_desktop(widget, geometry, host=None):
    host = host or desktop_host()
    if not host:
        return False
    user = C.WinDLL("user32", use_last_error=True)
    user.SetParent.argtypes = (W.HWND, W.HWND)
    user.SetParent.restype = W.HWND
    user.GetWindowLongW.argtypes = (W.HWND, C.c_int)
    user.SetWindowLongW.argtypes = (W.HWND, C.c_int, W.LONG)
    hwnd = int(widget.winId())
    style = user.GetWindowLongW(hwnd, -16)
    user.SetWindowLongW(hwnd, -16, W.LONG((style & ~0x80000000) | 0x40000000))
    C.set_last_error(0)
    user.SetParent(hwnd, host)
    if C.get_last_error():
        user.SetWindowLongW(hwnd, -16, style)
        return False
    widget.setGeometry(geometry)
    return True


def startup_command():
    command_shell = Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe"
    return f'"{command_shell}" /d /s /c ""{ROOT / "launch.bat"}""'


def startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY) as key:
            command, _ = winreg.QueryValueEx(key, STARTUP_NAME)
    except FileNotFoundError:
        return False
    return command == startup_command()


def set_startup(enabled):
    if enabled:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, STARTUP_NAME, 0, winreg.REG_SZ, startup_command())
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, STARTUP_NAME)
        except FileNotFoundError:
            pass


class DesktopClicks:
    DESKTOP_CLASSES = {"Progman", "WorkerW", "SHELLDLL_DefView", "SysListView32"}

    def __init__(self, desk):
        self.desk = desk
        self.press = None
        self.was_down = False
        self.user = C.WinDLL("user32")
        self.user.GetAsyncKeyState.argtypes = (C.c_int,)
        self.user.GetAsyncKeyState.restype = C.c_short
        self.user.GetForegroundWindow.restype = W.HWND
        self.user.GetCursorPos.argtypes = (C.POINTER(W.POINT),)
        self.user.WindowFromPoint.argtypes = (W.POINT,)
        self.user.WindowFromPoint.restype = W.HWND
        self.user.GetAncestor.argtypes = (W.HWND, W.UINT)
        self.user.GetAncestor.restype = W.HWND
        self.user.GetClassNameW.argtypes = (W.HWND, W.LPWSTR, C.c_int)
        self.timer = QTimer(desk)
        self.timer.timeout.connect(self.poll)
        self.timer.start(20)

    def over_desktop(self, *, require_focus=False):
        if QApplication.activeModalWidget():
            return False
        point = W.POINT()
        if not self.user.GetCursorPos(C.byref(point)):
            return False
        under_cursor = self.user.WindowFromPoint(point)
        foreground = self.user.GetForegroundWindow()
        if not under_cursor or not foreground:
            return False
        root = self.user.GetAncestor(under_cursor, 2)
        if not root:
            return False
        if not self.desk.attached:
            return root == int(self.desk.winId()) and (not require_focus or root == foreground)
        names = set()
        for window in ((root, foreground) if require_focus else (root,)):
            name = C.create_unicode_buffer(128)
            self.user.GetClassNameW(window, name, len(name))
            names.add(name.value)
        return names <= self.DESKTOP_CLASSES

    def poll(self):
        try:
            down = bool(self.user.GetAsyncKeyState(1) & 0x8000)
        except C.ArgumentError as exc:
            self.press = None
            diagnostics.failed("读取鼠标状态失败", exc)
            return
        if down == self.was_down:
            return
        self.was_down = down
        point = self.desk.stage.mapFromGlobal(QCursor.pos())
        if down:
            self.press = point if self.desk.stage.rect().contains(point) else None
            return
        press, self.press = self.press, None
        if (press is not None and self.desk.stage.rect().contains(point)
                and (point - press).manhattanLength() <= QApplication.startDragDistance()
                and self.over_desktop(require_focus=True)):
            self.desk.interact_at(point.x(), point.y())


def desktop_picture(screen):
    """Read Windows' per-monitor wallpaper without modifying desktop settings."""
    from desktop_audio import guid, Interface, ole, PTR, OUT
    clsid = guid("C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD")
    iid = guid("B92B56A9-8B55-4E14-9A89-0199BBB6F93B")
    pointer = PTR()
    if ole.CoCreateInstance(C.byref(clsid), None, 23, C.byref(iid), C.byref(pointer)) < 0:
        return ""
    api = Interface(pointer)
    def text_at(index, kind, arg):
        out = PTR()
        try:
            if api.call(index, (kind, OUT), arg, C.byref(out)) >= 0 and out:
                return C.wstring_at(out)
            return ""
        finally:
            if out:
                ole.CoTaskMemFree(out)
    try:
        g = screen.geometry()
        for index in range(api.scalar(6, W.UINT)):
            name = text_at(5, W.UINT, index)
            rect = W.RECT()
            if name and api.call(7, (W.LPCWSTR, C.POINTER(W.RECT)), name, C.byref(rect)) == 0:
                if (rect.left, rect.top) == (g.x(), g.y()):
                    path = text_at(4, W.LPCWSTR, name)
                    return QUrl.fromLocalFile(path).toString() if path and Path(path).is_file() else ""
        return ""
    except OSError:
        return ""
    finally:
        api.call(2, result=W.ULONG)


def windows_background(screen):
    color = C.windll.user32.GetSysColor(1)
    rgb = [color >> shift & 255 for shift in (0, 8, 16)]
    url = desktop_picture(screen)
    if not url and screen == QApplication.primaryScreen():
        path = C.create_unicode_buffer(32768)
        if C.windll.user32.SystemParametersInfoW(0x0073, len(path), path, 0):
            if path.value and Path(path.value).is_file():
                url = QUrl.fromLocalFile(path.value).toString()
    return {"url": url, "color": "rgb(%d,%d,%d)" % tuple(rgb)}


def position_hosted(window, screen, *, restore=False):
    # Windows uses physical client coordinates after SetParent, Qt uses logical sizes.
    user = C.WinDLL("user32")
    user.GetParent.argtypes = (W.HWND,)
    user.GetParent.restype = W.HWND
    user.ScreenToClient.argtypes = (W.HWND, C.POINTER(W.POINT))
    user.SetWindowPos.argtypes = (W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT)
    hwnd = int(window.winId())
    host = user.GetParent(hwnd)
    g = screen.geometry()
    corner = W.POINT(g.x(), g.y())
    if host and user.ScreenToClient(host, C.byref(corner)):
        scale = screen.devicePixelRatio()
        # Restore the child above the host background without activating it.
        flags = 0x0050 if restore else 0x0014
        user.SetWindowPos(hwnd, None, corner.x, corner.y,
                          round(g.width()*scale), round(g.height()*scale), flags)


class CharacterOverlay(QWidget):
    def __init__(self, screen, owner):
        from PySide6.QtGui import QColor
        super().__init__()
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.WindowTransparentForInput
                            | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.view = QWebEngineView(self)
        self.view.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self.view.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self.view.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.ready = False
        self.active = False
        self.owner = owner
        self.setWindowOpacity(0)
        self.view.loadFinished.connect(self.loaded)
        url = QUrl.fromLocalFile(str(ROOT / "stage.html"))
        url.setQuery("overlay=1")
        self.view.setUrl(url)

    def resizeEvent(self, event):
        self.view.setGeometry(self.rect())
        super().resizeEvent(event)

    def paintEvent(self, event):
        # Replace stale alpha in the backing store before painting the web view.
        with QPainter(self) as painter:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.fillRect(event.rect(), Qt.GlobalColor.transparent)

    def loaded(self, ok):
        self.ready = ok
        diagnostics.event("置顶页面就绪" if ok else "置顶页面加载失败")
        if ok:
            self.owner.update_stage()


def character_view(window):
    overlay = getattr(window, "character_overlay", None)
    return overlay.view if overlay and overlay.active else window.stage


def remove_overlay(window):
    overlay = getattr(window, "character_overlay", None)
    if overlay:
        window.character_overlay = None
        overlay.hide()
        overlay.deleteLater()


class SecondDesktop(QWidget):
    def __init__(self, owner, screen):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.owner = owner
        self.desktop_screen = screen
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.stage = QWebEngineView(self)
        self.stage.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.stage.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.ready = False
        self.problem = "加载中"
        self.attached = attach_to_desktop(self, screen.geometry())
        if not self.attached:
            self.problem = "桌面挂载失败"
            return
        self.stage.loadFinished.connect(self.loaded)
        self.stage.renderProcessTerminated.connect(self.terminated)
        self.stage.setUrl(QUrl.fromLocalFile(str(ROOT / "stage.html")))
        self.show()
        position_hosted(self, screen)
        self.click_input = DesktopClicks(self)

    def loaded(self, ok):
        self.ready = ok
        self.problem = "" if ok else "页面加载失败"
        if ok and self.owner.second is self:
            self.owner.last_audio_mouth = None
            self.owner.update_stage()

    def terminated(self, status, code):
        self.ready = False
        self.problem = f"渲染进程终止 {status.name} {code}"

    def resizeEvent(self, event):
        self.stage.setGeometry(self.rect())
        super().resizeEvent(event)

    def interact_at(self, x, y):
        self.owner.interact_at(x, y, self.stage)


class Desk(QWidget):
    default_wallpaper = find_default_background()
    character_assets = CHARACTERS
    builtin_models = MODELS
    # Portrait shown on marsha's card: use the bundled variant thumbnail when
    # present, otherwise fall back to the default variant stem.
    builtin_portrait = CHARACTERS / "l2d" / "l2d-thumbs" / f"{MODELS['默认'][1]}.webp"

    def __init__(self, preview):
        super().__init__()
        self.second = None
        self.edit_secondary = False
        self.desktop_screen = QApplication.primaryScreen()
        self.screen_area = self.desktop_screen.geometry()
        self.variant_request = None
        self.framing_preview = None
        self.last_actions = {}
        self.last_voices = {}
        self.warmed_stems = set()
        self.store = Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation
        ))
        self.store.mkdir(parents=True, exist_ok=True)
        self.backgrounds = ASSETS / "backgrounds"
        self.state_file = self.store / "scene.json"
        try:
            self.state = json.loads(self.state_file.read_text(encoding="utf-8"))
            if not isinstance(self.state, dict):
                self.state = {}
        except (ValueError, OSError):
            self.state = {}

        try:
            uttu.migrate_wallpapers(self.backgrounds, self.state)
        except OSError:
            import logging
            logging.exception("迁移壁纸目录失败")
        self.default_wallpaper = find_default_background()
        # Pin the bundled background as the starting wallpaper so a first run
        # does not come up with an empty stage.
        fallback_background = find_default_background()
        if not self.state.get("wallpaper") and fallback_background.is_file():
            self.state["wallpaper"] = str(fallback_background)

        saved_motion = self.state.get("motion")
        self.motion = dict(DEFAULT_MOTION_SETTINGS)
        if isinstance(saved_motion, dict):
            for key, default in DEFAULT_MOTION_SETTINGS.items():
                value = saved_motion.get(key)
                if type(value) is type(default):
                    self.motion[key] = value
        self.state["motion"] = self.motion
        self.support_checked = set()
        app_icon = QIcon(str(APP_ICON))
        if app_icon.isNull() or not APP_ICON.is_file():
            app_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        QApplication.instance().setWindowIcon(app_icon)
        self.setWindowIcon(app_icon)
        self.setWindowTitle("1999DeskPaper")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.stage = QWebEngineView(self)
        self.stage.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.stage.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.stage_problem = ""
        self.stage.loadFinished.connect(self.record_stage_load)
        self.stage.renderProcessTerminated.connect(self.record_stage_exit)
        self.stage.loadFinished.connect(self.update_stage)
        self.stage.setUrl(QUrl.fromLocalFile(str(ROOT / "stage.html")))
        self.menu = QWidget(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.menu.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.menu.setObjectName("desktopSettings")
        self.menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        drawer_qss, self.panel_style, rail_qss = interface_styles()
        self.menu.setStyleSheet(rail_qss)
        self.panel_style += rail_qss
        layout = QHBoxLayout(self.menu)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.drawer = QWidget()
        self.drawer.setObjectName("l2dDrawer")
        self.drawer.setFixedWidth(DRAWER_WIDTH)
        self.drawer.setStyleSheet(drawer_qss)
        drawer = QVBoxLayout(self.drawer)
        drawer.setContentsMargins(0, 0, 0, 0)
        drawer.setSpacing(0)

        self.drawer_scroll = QScrollArea()
        self.drawer_scroll.setObjectName("l2dScroll")
        self.drawer_scroll.setWidgetResizable(True)
        self.drawer_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rows = QWidget()
        rows.setObjectName("l2dList")
        self.drawer_layout = QVBoxLayout(rows)
        self.drawer_layout.setContentsMargins(0, 0, 0, 0)
        self.drawer_layout.setSpacing(0)
        self.drawer_scroll.setWidget(rows)
        drawer.addWidget(self.drawer_scroll)
        self.drawer_status = QLabel()
        self.drawer_status.setObjectName("l2dStatus")
        self.drawer_status.setWordWrap(True)
        self.drawer_status.hide()
        drawer.addWidget(self.drawer_status)
        self.drawer_adjust = QPushButton("调整构图")
        self.drawer_adjust.setObjectName("l2dAdjust")
        self.drawer_adjust.setFixedHeight(31)
        self.drawer_adjust.clicked.connect(self.adjust_framing)
        drawer.addWidget(self.drawer_adjust)

        layout.addWidget(self.drawer, 0, Qt.AlignmentFlag.AlignTop)
        self.drawer.hide()
        self.atmosphere = Atmosphere(self)
        self.build_rail(layout)
        self.fade = QPropertyAnimation(self.menu, b"windowOpacity", self)
        self.fade.setDuration(210)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.finished.connect(self.finish_fade)
        self.manual_menu = False
        self.dismissed = False
        self.hide_at = 0
        self.tray = QSystemTrayIcon(app_icon, self)
        tray_menu = QMenu()
        self.reveal_action = tray_menu.addAction("显示控制条")
        self.reveal_action.triggered.connect(lambda: self.show_menu())
        self.tray.activated.connect(self.tray_activated)
        self.hover_action = tray_menu.addAction("启用右上角热区")
        self.hover_action.setCheckable(True)
        self.hover_action.setChecked(self.motion["edge_hover_enabled"])
        self.hover_action.triggered.connect(lambda on: self.set_motion("edge_hover_enabled", on))
        tray_menu.addSeparator()
        self.startup_action = tray_menu.addAction("开机自启动")
        self.startup_action.setCheckable(True)
        self.startup_action.triggered.connect(self.toggle_startup)
        tray_menu.aboutToShow.connect(self.refresh_startup_action)
        self.refresh_startup_action()
        tray_menu.addAction("退出", QApplication.instance().quit)
        self.tray.setContextMenu(tray_menu)
        self.tray_menu = tray_menu
        self.tray.show()

        self.setGeometry(self.screen_area)
        self.attached = not preview and attach_to_desktop(self, self.screen_area)
        if not self.attached:
            self.setWindowTitle("1999DeskPaper · 预览")
            self.setWindowFlags(Qt.WindowType.Window)
            self.resize(1100, 650)
        self.show()
        self.layout_timer = QTimer(self)
        self.layout_timer.setSingleShot(True)
        self.layout_timer.setInterval(300)
        self.layout_timer.timeout.connect(self.sync_screens)
        self.system_timer = QTimer(self)
        self.system_timer.timeout.connect(self.refresh_system_background)
        self.system_timer.start(15000)
        if self.attached:
            self.desktop_id = current_virtual_desktop()
            self.host_timer = QTimer(self)
            self.host_timer.timeout.connect(self.check_desktop_host)
            self.host_timer.start(1000)
        app = QApplication.instance()
        app.screenAdded.connect(self.watch_screen)
        app.screenRemoved.connect(self.queue_layout)
        app.primaryScreenChanged.connect(self.queue_layout)
        for screen in app.screens():
            self.watch_screen(screen)
        self.click_input = DesktopClicks(self)
        self.input = DesktopMotion(self)
        if self.input.hotkey:
            self.reveal_action.setText("显示控制条    " + self.input.hotkey)
        else:
            diagnostics.event("全局快捷键注册失败，请用托盘打开控制条")
        if self.attached:
            self.menu_layer_timer = QTimer(self)
            self.menu_layer_timer.timeout.connect(self.sync_menu_layer)
            self.menu_layer_timer.start(350)
            app.focusWindowChanged.connect(self.sync_menu_layer)
        preferences = self.state.get("desktop_audio")
        self.audio_follow = AudioFollow(self, preferences if isinstance(preferences, dict) else {})
        self.audio_follow.level_changed.connect(self.send_audio_level)
        self.audio_follow.changed.connect(self.save_audio_settings)
        self.stage.loadFinished.connect(self.audio_follow.send)
        QApplication.instance().aboutToQuit.connect(self.audio_follow.close)
        self.audio_follow.start()
        self.preload_voices(self.state.get('character', 'marsha'))
        self.preload_interactions()

    def resizeEvent(self, event):
        self.stage.setGeometry(self.rect())
        super().resizeEvent(event)

    def closeEvent(self, event):
        QApplication.instance().quit()
        super().closeEvent(event)

    def refresh_startup_action(self):
        try:
            self.startup_action.setChecked(startup_enabled())
        except OSError:
            self.startup_action.setChecked(False)

    def toggle_startup(self, enabled):
        try:
            set_startup(enabled)
        except OSError:
            self.tray.showMessage("1999Desk", "无法更新开机自启动，请重试。")
        self.refresh_startup_action()

    def build_rail(self, layout):
        rail = QFrame()
        rail.setObjectName("suitcaseRail")
        rail.setFixedWidth(RAIL_WIDTH)
        layout.addWidget(rail, 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout(rail)
        column.setContentsMargins(1, 2, 1, 1)
        column.setSpacing(0)

        def band(name):
            widget = QWidget()
            widget.setObjectName(name)
            widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            row = QHBoxLayout(widget)
            row.setContentsMargins(13, 7, 10, 7)
            column.addWidget(widget)
            return row

        header = band("railHeader")
        brand = QLabel("1999   /   DESK")
        brand.setObjectName("railBrand")
        header.addWidget(brand, 1)
        close = QPushButton("×")
        close.setAccessibleName("收起控制条")
        close.setObjectName("railTinyBtn")
        close.setFixedSize(24, 22)
        close.clicked.connect(self.dismiss_menu)
        header.addWidget(close)

        identity = band("railIdentity")
        self.avatar = QLabel()
        self.avatar.setObjectName("railAvatar")
        self.avatar.setFixedSize(42, 42)
        identity.addWidget(self.avatar)
        labels = QVBoxLayout()
        labels.setSpacing(3)
        self.char_label = QLabel()
        self.garment_label = QLabel()
        for widget, name in ((self.char_label, "railCharName"), (self.garment_label, "railGarmentName")):
            widget.setObjectName(name)
            widget.setTextFormat(Qt.TextFormat.PlainText)
            labels.addWidget(widget)
        identity.addLayout(labels, 1)

        self.navigation = {}
        for icon, label, callback in (
            ("wallpaper", "背景剪贴簿", self.choose_wallpaper),
            ("people", "人物档案", self.choose_character),
            ("l2d", "切换衣着", self.toggle_drawer),
            ("interact", "动作与台词", self.show_interactions),
            ("record", "氛围制造机", self.atmosphere.dialog),
            ("settings", "设置", self.open_audio_settings),
        ):
            button = QPushButton(menu_icon(icon), "   " + label)
            button.setObjectName("railNavBtn")
            button.setIconSize(QSize(18, 18))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(callback)
            column.addWidget(button)
            self.navigation[icon] = button
        self.navigation["l2d"].setCheckable(True)
        quick = band("railQuickBar")
        for label, key, callback in (
                ("构图", "frame", self.adjust_framing),
                ("静音", "mute", lambda on: self.set_motion("voice_muted", on)),
                ("锁定热区", "lock", lambda on: self.set_motion("edge_hover_enabled", not on))):
            button = QPushButton(label)
            button.setObjectName("railChip")
            button.setCheckable(key != "frame")
            button.clicked.connect(callback)
            quick.addWidget(button, 1)
            self.navigation[key] = button
        self.refresh_rail()

    def identity(self):
        slug = self.state.get("character", "marsha")
        record = self.state.get("characters", {}).get(slug, {})
        title = record.get("title") or {"marsha": "玛尔莎", "sentinel": "玛丽安娜"}.get(slug, slug)
        stem = self.current_stem()
        garment = next((uttu.variant_title(name, ident) for name, ident in record.get("variants", ())
                        if ident == stem), self.state.get("model") or "")
        return title or "", garment

    def refresh_rail(self):
        stem = self.current_stem()
        title, garment = self.identity()
        for label, text in ((self.char_label, title or "选择人物"), (self.garment_label, garment)):
            label.setText(label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 158))
            label.setToolTip(text)
        path = CHARACTERS / "l2d" / "l2d-thumbs" / f"{stem}.webp"
        if path.is_file():
            pixmap = variant_pixmap(path, 84, ring=True)
            pixmap.setDevicePixelRatio(2)
            self.avatar.setPixmap(pixmap)
        else:
            self.avatar.setPixmap(menu_icon("people").pixmap(30, 30))
        self.navigation["mute"].setChecked(self.motion["voice_muted"])
        self.navigation["lock"].setChecked(not self.motion["edge_hover_enabled"])
        self.navigation["l2d"].setEnabled(bool(stem))
        for key in ("frame", "interact"):
            self.navigation[key].setEnabled(bool(stem and not self.state.get("character_hidden")))

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_menu()

    def fade_menu(self, value):
        self.fade.stop()
        self.fade.setStartValue(self.menu.windowOpacity())
        self.fade.setEndValue(value)
        self.fade.start()

    def finish_fade(self):
        if self.fade.endValue() == 0.0:
            self.menu.hide()
            self.drawer.hide()
            self.navigation["l2d"].setChecked(False)
            self.manual_menu = False

    def hide_menu(self):
        if self.menu.isVisible() and self.fade.endValue() != 0.0:
            self.fade_menu(0.0)

    def dismiss_menu(self):
        self.dismissed = True
        self.hide_menu()

    def show_menu(self, *, manual=True):
        if QApplication.activeModalWidget() or self.input.locked:
            return
        self.manual_menu = manual
        self.dismissed = False
        self.hide_at = monotonic() + (4 if manual else 1.4)
        self.refresh_rail()
        if not self.menu.isVisible():
            self.menu.setWindowOpacity(0)
        self.position_menu()
        self.menu.show()
        if manual or not self.attached:
            self.menu.raise_()
        self.sync_menu_layer()
        self.fade_menu(1.0)

    def sync_menu_layer(self, *_):
        if self.attached and self.menu.isVisible() and not self.manual_menu:
            pin_above_desktop(self.menu)

    def position_menu(self):
        self.menu.layout().activate()
        self.menu.adjustSize()
        area = QApplication.primaryScreen().availableGeometry()
        self.menu.move(area.right() - self.menu.width() - 14, area.top() + 14)
        self.sync_menu_layer()

    def toggle_menu(self):
        if self.menu.isVisible():
            self.dismiss_menu()
        else:
            self.show_menu()

    def set_motion(self, key, value):
        self.motion[key] = value
        if key == "random_voice_interval":
            self.input.last_voice = monotonic()
        self.hover_action.setChecked(self.motion["edge_hover_enabled"])
        self.input.previous = None
        self.input.last_input = monotonic()
        self.save_scene()
        self.input.check_power()

    def motion_config(self):
        config = {"voiceMuted": self.motion["voice_muted"]}
        for name, js in (("parallax", "parallax"), ("breathe", "breathe"), ("look_at", "lookAt")):
            config[js + "Enabled"] = self.motion[name + "_enabled"]
            config[js + "Strength"] = self.motion[name + "_strength"] / 100
        return config

    def ambient_motion(self):
        stem = self.current_stem()
        if not stem or self.state.get("character_hidden"):
            return
        try:
            action = uttu.interaction_motion(stem, CHARACTERS, CHARACTERS,
                                             self.last_actions.get(stem), zone="idle")
        except OSError:
            return
        url = QUrl.fromLocalFile(str(action)).toString() if action else None
        for window in self.input.windows():
            character_view(window).page().runJavaScript(
                "window.playAmbientMotion?.(" + json.dumps(url) + ")")

    def show_interactions(self):
        dialog = PanelDialog(self, "动作与台词")
        talk = QPushButton("下一句台词")
        talk.setObjectName("talkNowBtn")
        talk.clicked.connect(lambda: self.interact_at(None, None))
        dialog.body.addWidget(talk)
        grid = QGridLayout()
        dialog.body.addLayout(grid)
        motions = uttu.list_interaction_motions(self.current_stem(), CHARACTERS, CHARACTERS)
        def preview(url):
            self.input.last_input = monotonic()
            self.character_stage.page().runJavaScript(
                "window.triggerPreviewMotion?.(" + json.dumps(url) + ")")
        for index, (label, name, path) in enumerate(motions or [("随机动作", "", None)]):
            button = QPushButton(label)
            button.setToolTip(name)
            button.setObjectName("motionChip")
            url = QUrl.fromLocalFile(str(path)).toString() if path else None
            button.clicked.connect(lambda checked=False, value=url: preview(value))
            grid.addWidget(button, index // 3, index % 3)
        dialog.adjustSize()
        area = self.desktop_screen.availableGeometry()
        dialog.move(max(area.left(), self.menu.x() - dialog.width() - 8), self.menu.y())
        dialog.exec()
        dialog.deleteLater()

    def check_desktop_host(self):
        desktop_id = current_virtual_desktop()
        switched = desktop_id is not None and desktop_id != self.desktop_id
        user = C.WinDLL("user32")
        user.GetParent.argtypes = (W.HWND,)
        user.GetParent.restype = W.HWND
        user.IsWindowVisible.argtypes = (W.HWND,)
        host = desktop_host(create=False)
        if not host or not user.IsWindowVisible(host):
            return
        restored = False
        for window in (self, self.second):
            if not window or not window.attached or window.desktop_screen not in QApplication.screens():
                continue
            hwnd = int(window.winId())
            if user.GetParent(hwnd) != host:
                if not attach_to_desktop(window, window.desktop_screen.geometry(), host):
                    diagnostics.event("桌面重新挂载失败", "主屏" if window is self else "副屏")
                    continue
            elif not switched and user.IsWindowVisible(hwnd) and window.isVisible():
                continue
            window.show()
            position_hosted(window, window.desktop_screen, restore=True)
            window.stage.show()
            window.stage.page().setVisible(True)
            window.stage.update()
            restored = True
        if desktop_id is not None:
            self.desktop_id = desktop_id
        if switched:
            diagnostics.event("虚拟桌面切换")
        if restored:
            diagnostics.event("桌面窗口恢复")
            self.update_stage()
            QTimer.singleShot(500, self, self.sync_screens)

    def refresh_system_background(self):
        for window, key in ((self, "show_wallpaper"), (self.second, "second_show_wallpaper")):
            if window and not self.state.get(key, True) and window.desktop_screen in QApplication.screens():
                background = windows_background(window.desktop_screen)
                window.stage.page().runJavaScript("window.setSystemBackground?.(" + json.dumps(background) + ")")

    def queue_layout(self, *_):
        self.layout_timer.start()

    def watch_screen(self, screen):
        screen.geometryChanged.connect(self.queue_layout)
        screen.availableGeometryChanged.connect(self.queue_layout)
        screen.logicalDotsPerInchChanged.connect(self.queue_layout)
        self.queue_layout()

    def sync_screens(self):
        primary = QApplication.primaryScreen()
        if not primary or not self.attached:
            return
        self.desktop_screen = primary
        self.screen_area = primary.geometry()
        position_hosted(self, primary)
        self.position_menu()
        target = next((s for s in QApplication.screens() if s != primary), None)
        if target and "second_wallpaper" not in self.state:
            self.state["second_wallpaper"] = self.state.get("wallpaper", "")
        if self.second and (self.second.desktop_screen is not target or not self.second.attached):
            old, self.second = self.second, None
            if hasattr(old, "click_input"):
                old.click_input.timer.stop()
            remove_overlay(old)
            old.hide()
            old.deleteLater()
        if target:
            if not self.second:
                self.second = SecondDesktop(self, target)
            elif self.second.attached:
                position_hosted(self.second, target)
        self.update_stage()

    def present_scene(self, window, scene):
        self.input.sync_clicks(window)
        window.last_scene = scene
        window.scene_revision = getattr(window, "scene_revision", 0) + 1
        revision = window.scene_revision
        overlay = getattr(window, "character_overlay", None)
        pin = self.state.get("character_topmost") and scene.get("model")
        if pin and not overlay:
            overlay = CharacterOverlay(window.desktop_screen, self)
            window.character_overlay = overlay
            overlay.show()

        def send(view, data):
            view.page().runJavaScript("window.setScene?.(" + json.dumps(data) + ")")

        background = dict(scene, characterHidden=True)
        background.pop("model", None)
        if pin and overlay.ready:
            overlay.setGeometry(window.desktop_screen.geometry())
            send(overlay.view, dict(scene, overlayOnly=True))
            if overlay.active:
                send(window.stage, background)
                return
            send(window.stage, scene)
        else:
            send(window.stage, scene)
            if not overlay or pin:
                return
            if not overlay.active or not scene.get("model"):
                remove_overlay(window)
                return

        # Keep the previous character visible until the replacement has painted.
        destination = overlay.view if pin else window.stage
        def current():
            return (window.scene_revision == revision
                    and getattr(window, "character_overlay", None) is overlay)

        def check_frame(attempt=0):
            if not current():
                return
            def complete(rendered):
                if not current():
                    return
                if rendered:
                    if pin:
                        diagnostics.event("置顶接管成功", "主屏" if window is self else "副屏")
                        overlay.active = True
                        overlay.setWindowOpacity(1)
                        send(window.stage, background)
                    else:
                        diagnostics.event("取消置顶交接完成", "主屏" if window is self else "副屏")
                        remove_overlay(window)
                    self.last_audio_mouth = None
                    self.audio_follow.send()
                elif attempt < 100:
                    QTimer.singleShot(100, self, lambda: check_frame(attempt + 1))
                else:
                    diagnostics.event("人物交接超时", "置顶" if pin else "返回桌面")
                    remove_overlay(window)
            destination.page().runJavaScript(
                "window.paintedModel === " + json.dumps(scene["model"]), complete)
        check_frame()

    def wallpaper_layout(self, prefix, path):
        layouts = self.state.setdefault(prefix + "wallpaper_layouts", {})
        legacy = self.state.pop(prefix + "wallpaper_layout", None)
        if legacy:
            selected = self.state.get(prefix + "wallpaper") or self.default_wallpaper
            layouts.setdefault(str(Path(selected).resolve()), legacy)
        return layouts.get(str(path.resolve()), {})

    def display_option(self, key, value):
        diagnostics.event("显示设置变更", f"{key}={value}")
        self.state[key] = value
        self.save_scene()

    def save_scene(self):
        temporary = self.state_file.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.state_file)
        except OSError as error:
            diagnostics.failed("配置保存失败", error)
            raise
        self.update_stage()

    @Slot()
    @Slot(bool)
    def update_stage(self, ready=True):
        if not ready or not QApplication.primaryScreen():
            return
        self.desktop_screen = QApplication.primaryScreen()
        fallback_background = find_default_background()
        background = Path(self.state.get("wallpaper") or fallback_background)
        if not background.is_file():
            background = fallback_background
        bottom_inset = max(
            0, self.desktop_screen.geometry().bottom()
            - self.desktop_screen.availableGeometry().bottom()
        ) if self.attached else 0
        if self.menu.isVisible():
            self.refresh_rail()
        title, _ = self.identity()
        scene = {
            "motionConfig": self.motion_config(),
            "motionPaused": self.input.paused,
            "fps": self.input.fps,
            "atmosphere": self.atmosphere.visual(),
            "characterName": title,
            "wallpaper": QUrl.fromLocalFile(str(background)).toString() if background.is_file() else "",
            "fallbackWallpaper": QUrl.fromLocalFile(str(fallback_background)).toString()
            if fallback_background.is_file() else "",
            "hideWallpaper": not self.state.get("show_wallpaper", True),
            "wallpaperLayout": self.wallpaper_layout("", background),
            "bottomInset": bottom_inset,
            "characterHidden": bool(self.state.get("character_hidden")),
        }
        stem = self.current_stem()
        if stem and not scene["characterHidden"]:
            if not self.edit_secondary and self.framing_preview and self.framing_preview[0] == stem:
                scene["framing"] = self.framing_preview[1]
            else:
                scene["framing"] = self.state.get("framing", {}).get(stem, {})
            if stem not in self.support_checked:
                try:
                    uttu.sync_optional_support_files(stem, CHARACTERS)
                    self.support_checked.add(stem)
                except OSError as error:
                    diagnostics.failed("同步造型物理文件失败", error)
            for folder in (CHARACTERS / "l2d" / "cubism" / stem, CHARACTERS / "l2d" / "spine" / stem,
                           CHARACTERS / "l2d" / "models" / stem):
                manifest = folder / f"{stem}.model3.json"
                if not manifest.is_file():
                    manifest = folder / f"{stem}.skel"
                if manifest.is_file():
                    scene["model"] = QUrl.fromLocalFile(str(manifest)).toString()
                    break
        self.wallpaper_diagnostic = {
            "selected": self.state.get("wallpaper"),
            "default": str(fallback_background),
        }
        other = self.second
        if other and other.ready and other.desktop_screen in QApplication.screens():
            screen = other.desktop_screen
            path = Path(self.state.get("second_wallpaper") or fallback_background)
            if not path.is_file():
                path = fallback_background
            secondary = dict(scene,
                wallpaperLayout=self.wallpaper_layout("second_", path),
                hideWallpaper=not self.state.get("second_show_wallpaper", True),
                wallpaper=QUrl.fromLocalFile(str(path)).toString() if path.is_file() else "",
                bottomInset=max(0, screen.geometry().bottom()-screen.availableGeometry().bottom()),
                framing=self.state.get("second_framing", {}).get(stem, {}))
            if self.edit_secondary and self.framing_preview and self.framing_preview[0] == stem:
                secondary["framing"] = self.framing_preview[1]
            if secondary["hideWallpaper"]:
                secondary["systemBackground"] = windows_background(screen)
            self.present_scene(other, secondary)
        if scene["hideWallpaper"]:
            scene["systemBackground"] = windows_background(self.desktop_screen)
        self.diagnostic_scene = scene
        self.present_scene(self, scene)
        self.last_audio_mouth = None
        self.audio_follow.send()

    def preload_voices(self, slug):
        if slug and slug != "marsha":
            submit(lambda: voice.voice_pack(slug, CHARACTERS, CHARACTERS), lambda _pack, _error: None)

    def preload_interactions(self):
        stem = self.current_stem()
        if not stem or stem in self.warmed_stems:
            return
        if (CHARACTERS / "l2d" / "spine" / stem / f"{stem}.skel").is_file() or (
                CHARACTERS / "l2d" / "models" / stem / f"{stem}.skel").is_file():
            return
        self.warmed_stems.add(stem)
        slug = self.state.get("character", "marsha")

        def warm():
            uttu.preload_interaction_motions(stem, CHARACTERS, CHARACTERS)
            if slug in ("marsha", "sentinel"):
                for mood in voice.EXPRESSION_MOTIONS:
                    voice.voice_expression(stem, mood, CHARACTERS, CHARACTERS)
                    voice.facial_expression(stem, mood, CHARACTERS, CHARACTERS)

        def warmed(_result, error):
            if error:
                self.warmed_stems.discard(stem)

        submit(warm, warmed)

    def random_voice(self):
        # Only one screen speaks, even when the wallpaper is mirrored.
        def start(busy=False):
            if (not busy and self.motion["random_voice_interval"] and not self.input.paused
                    and not self.atmosphere.power and not self.state.get("character_hidden")):
                self.interact_at(None, None, automatic=True)
        if self.second and self.second.ready:
            character_view(self.second).page().runJavaScript("window.voiceBusy?.() ?? false", start)
        else:
            start()

    def interact_at(self, x, y, target=None, *, automatic=False):
        window = self.second if target is not None else self
        if not automatic:
            self.input.interaction()
        view = character_view(window)
        def clicked(raw):
            if not raw or (target is not None and (not self.second or self.second.stage is not target)):
                return
            if character_view(window) is not view:
                return
            request = json.loads(raw)
            slug = self.state.get("character", "marsha")
            stem = self.current_stem()
            if not request or not stem or not slug:
                return

            action = None
            line = None
            try:
                line = voice.choose_voice(
                    slug, stem, CHARACTERS, CHARACTERS, self.last_voices.get(stem), allow_download=False,
                    desktop=True, zone=request.get("zone"),
                    language=self.state.get("characters", {}).get(slug, {}).get("voice_language", "en"),
                )
            except (OSError, ValueError):
                pass
            if not automatic and not line and not request["spine"]:
                try:
                    action = uttu.interaction_motion(
                        stem, CHARACTERS, CHARACTERS, self.last_actions.get(stem), zone=request.get("zone")
                    )
                except OSError:
                    pass
            if action:
                self.last_actions[stem] = action.name
            sound = None
            if line:
                self.input.last_voice = monotonic()
                path, transcript, _, cue = line
                self.last_voices[stem] = path.name
                sound = {"url": QUrl.fromLocalFile(str(path)).toString(), "text": transcript}
                try:
                    sound["cues"] = voice.performance(
                        cue, stem, CHARACTERS, request["spine"],
                        lambda file: QUrl.fromLocalFile(str(file)).toString(),
                    )
                except (OSError, ValueError, KeyError):
                    sound["cues"] = []
            motion_url = QUrl.fromLocalFile(str(action)).toString() if action else None
            payload = json.dumps([request["token"], motion_url, sound])
            view.page().runJavaScript(f"window.playCharacterAction?.(...{payload})")

        call = "beginManualInteraction?.()" if x is None else f"clickCharacter?.({x}, {y})"
        if automatic:
            call = "beginManualInteraction?.(true)"
        script = f"JSON.stringify(window.{call} ?? null)"
        view.page().runJavaScript(script, clicked)

    def current_stem(self):
        character = self.state.get("character", "marsha")
        selected = self.state.get("model")
        stem = MODELS[selected][1] if character == "marsha" and selected in MODELS else selected
        return stem if character and isinstance(stem, str) and stem.isdigit() else None

    def adjust_framing(self):
        stem = self.current_stem()
        if not stem:
            return
        saved = self.state.get("framing", {}).get(stem, {})
        dialog = PanelDialog(self, "调整这套造型的构图")
        form = QFormLayout()
        dialog.body.addLayout(form)
        controls = {}
        defaults = {"x": 0, "y": 0, "scale": 100}
        for key, label, low, high in (
            ("x", "左右（负值向左）", -45, 45),
            ("y", "上下（负值向上）", -55, 55),
            ("scale", "缩放", 50, 200),
        ):
            control = DragSpinBox()
            control.setRange(low, high)
            control.setSuffix("%")
            control.setValue(saved.get(key, defaults[key]))
            controls[key] = control
            form.addRow(label, control)

        def values():
            return {key: control.value() for key, control in controls.items()}

        drafts = [dict(saved), dict(self.state.get("second_framing", {}).get(stem, {}))]
        self.edit_secondary = False
        if len(QApplication.screens()) > 1:
            picker = PanelCombo()
            picker.addItems(["主屏", "副屏"])
            form.insertRow(0, "调整屏幕", picker)
            def switch(index):
                drafts[int(self.edit_secondary)] = values()
                self.edit_secondary = bool(index)
                for key, spin in controls.items():
                    spin.blockSignals(True)
                    spin.setValue(drafts[index].get(key, defaults[key]))
                    spin.blockSignals(False)
                preview()
            picker.currentIndexChanged.connect(switch)

        def preview():
            self.framing_preview = (stem, values())
            self.update_stage()

        for control in controls.values():
            control.valueChanged.connect(preview)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel |
            QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        reset = buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults)
        reset.setText("恢复默认")

        def restore():
            for key, control in controls.items():
                control.setValue(defaults[key])

        reset.clicked.connect(restore)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        dialog.adjustSize()
        area = self.menu.screen().availableGeometry()
        anchor = self.menu.mapToGlobal(QPoint(0, -12))
        x = max(area.left(), min(anchor.x() - dialog.width() - 8, area.right() + 1 - dialog.width()))
        y = max(area.top(), min(anchor.y() + 12, area.bottom() + 1 - dialog.height()))
        dialog.move(x, y)
        result = dialog.exec()
        self.framing_preview = None
        drafts[int(self.edit_secondary)] = values()
        self.edit_secondary = False
        if result == QDialog.DialogCode.Accepted:
            for key, draft in zip(("framing", "second_framing"), drafts):
                saved_framing = self.state.setdefault(key, {})
                if not draft or draft == defaults:
                    saved_framing.pop(stem, None)
                else:
                    saved_framing[stem] = draft
            self.save_scene()
        else:
            self.update_stage()
        dialog.deleteLater()

    def apply_wallpaper(self, path, secondary=False):
        prefix = "second_" if secondary else ""
        self.wallpaper_layout(prefix, path)
        diagnostics.event("切换壁纸", "副屏" if secondary else "主屏")
        self.atmosphere.cfg["video"] = ""
        self.state[prefix+"wallpaper"] = str(path)
        self.state[prefix+"show_wallpaper"] = True
        self.save_scene()

    @Slot(bool, float)
    def send_audio_level(self, active, level):
        stem = self.current_stem()
        choice = self.audio_follow.config["mouths"].get(stem, "")
        mouth = mouth_options(stem, str(CHARACTERS)).get(choice, ("", {}))[1]
        face_choice = self.audio_follow.config["expressions"].get(stem, "")
        face = expression_options(stem, str(CHARACTERS)).get(face_choice, ("", []))[1]
        signature = (stem, choice, face_choice)
        changed = getattr(self, "last_audio_mouth", None) != signature
        self.last_audio_mouth = signature
        payload = json.dumps([active, level, mouth if changed else None, face if changed else None])
        character_view(self).page().runJavaScript(f"window.updateDesktopAudio?.(...{payload})")
        if self.second and self.second.ready:
            character_view(self.second).page().runJavaScript(f"window.updateDesktopAudio?.(...{payload})")

    def save_audio_settings(self):
        self.state["desktop_audio"] = dict(self.audio_follow.config)
        self.save_scene()

    def desktop_diagnostics(self):
        user = C.WinDLL("user32")
        user.GetParent.argtypes = (W.HWND,)
        user.GetParent.restype = W.HWND
        user.FindWindowW.argtypes = (W.LPCWSTR, W.LPCWSTR)
        user.FindWindowW.restype = W.HWND
        user.IsWindowVisible.argtypes = (W.HWND,)
        user.IsWindowVisible.restype = W.BOOL
        parent = user.GetParent(int(self.winId())) if self.attached else None
        native = []
        if self.attached:
            host = desktop_host(create=False)
            for title, window in (("主屏", self), ("副屏", self.second)):
                if window is None:
                    continue
                hwnd = int(window.winId())
                matches = bool(host and user.GetParent(hwnd) == host)
                visible = bool(user.IsWindowVisible(hwnd))
                level = "正常" if matches and visible else "警告"
                native.append(f"{title} Windows 挂载 {level} | 当前宿主匹配 {matches} | 窗口可见标记 {visible}")
        user.GetWindowLongW.argtypes = (W.HWND, C.c_int)
        user.GetWindowLongW.restype = W.LONG
        menu_top = bool(user.GetWindowLongW(int(self.menu.winId()), -20) & 8)
        native.append("菜单 Windows 层级：" + ("警告，菜单处于最上层" if menu_top else "普通层"))

        taskbar = user.FindWindowW("Shell_TrayWnd", None)
        if taskbar:
            taskbar_state = "Windows 标记为可见" if user.IsWindowVisible(taskbar) else "Windows 标记为隐藏"
        else:
            taskbar_state = "未找到 Windows 任务栏窗口"
        inset = getattr(self, "diagnostic_scene", {}).get("bottomInset", 0)
        area = self.stage.size()
        return [
            *native,
            f"桌面挂载：{'已连接宿主窗口' if parent else '宿主窗口已断开' if self.attached else '普通窗口模式'}",
            f"自动识别显示器：{len(QApplication.screens())} 块",
            "主屏背景：" + ("应用壁纸" if self.state.get("show_wallpaper", True) else "应用壁纸已隐藏"),
            "副屏：" + ((self.second.problem or "页面已加载") if self.second else "未启用或未连接"),
            "副屏背景：" + (Path(self.state.get("second_wallpaper") or "").name or "默认" if self.state.get("second_show_wallpaper", True) else "应用壁纸已隐藏"),
            f"Windows 任务栏：{taskbar_state} | 底部预留 {inset} px",
            f"渲染控件：{area.width()} × {area.height()} | 菜单窗口："
            f"{'已显示' if self.menu.isVisible() else '已隐藏'}",
        ]

    @property
    def character_stage(self):
        return character_view(self)

    def record_stage_load(self, ready):
        self.stage_problem = "" if ready else "桌面渲染页面加载失败"

    def record_stage_exit(self, status, code):
        if "--software-gpu" not in sys.argv and status.name in ("CrashedTerminationStatus", "AbnormalTerminationStatus"):
            QApplication.exit(77)
        self.stage_problem = f"渲染进程已终止（{status.name}，退出码 {code}）"

    def open_audio_settings(self):
        dialog = AudioSettings(self, self.audio_follow)
        dialog.exec()
        dialog.refresh_timer.stop()
        dialog.screen_timer.stop()
        if not self.audio_follow.config["enabled"]:
            self.audio_follow.close()
        dialog.deleteLater()

    def choose_wallpaper(self):
        ResourceLibrary(self).exec()

    def choose_character(self):
        ResourceLibrary(self, people=True).exec()

    def use_character(self, slug, *, show=True):
        self.state["character_hidden"] = not show
        self.state["character"] = slug
        if slug == "marsha":
            selected = self.state.get("characters", {}).get(slug, {}).get("default", "默认")
        elif slug:
            selected = self.state["characters"][slug]["default"]
        else:
            selected = None
        self.select_model(selected)
        self.preload_voices(slug)

    def select_model(self, name):
        self.variant_request = None
        self.state["model"] = name
        self.save_scene()
        self.preload_interactions()
        if self.drawer.isVisible():
            self.populate_drawer()
            self.position_menu()

    def populate_drawer(self):
        self.variant_rows = {}
        scrollbar = self.drawer_scroll.verticalScrollBar()
        previous_scroll = scrollbar.value()
        while self.drawer_layout.count():
            self.drawer_layout.takeAt(0).widget().deleteLater()
        self.drawer_status.hide()
        selected = self.state.get("model")
        character = self.state.get("character", "marsha")
        self.drawer_scroll.setVisible(bool(selected and character))
        self.drawer_adjust.setVisible(bool(selected and character))
        if not selected or not character:
            self.drawer_status.setText("请先选择人物")
            self.drawer_status.show()
            return
        if character == "marsha":
            variants = [(name, name, model[1]) for name, model in MODELS.items()]
            built_in = {stem for _, _, stem in variants}
            installed = self.state.get("characters", {}).get(character, {}).get("variants", ())
            variants.extend((uttu.variant_title(name, stem), stem, stem)
                            for name, stem in installed if stem not in built_in)
        else:
            record = self.state["characters"][character]
            variants = [(uttu.variant_title(name, ident), ident, ident)
                        for name, ident in record["variants"]]
        max_rows = min(6, max(1, (self.desktop_screen.availableGeometry().height() - 195)
                               // VARIANT_HEIGHT))
        self.drawer_scroll.setFixedHeight(min(max_rows, max(1, len(variants))) * VARIANT_HEIGHT)
        for name, ident, stem in variants:
            button = QPushButton(name)
            button.setObjectName("variantRow")
            button.setFixedHeight(VARIANT_HEIGHT)
            button.setIconSize(QSize(28, 28))
            self.variant_rows[stem] = button
            self.load_variant_icon(stem, button)
            button.setCheckable(True)
            button.setChecked(ident == selected)
            button.clicked.connect(
                lambda checked=False, value=ident, control=button:
                self.apply_variant(character, value, control)
            )
            self.drawer_layout.addWidget(button)
        self.drawer_layout.activate()
        scrollbar.setValue(previous_scroll)

    def load_variant_icon(self, stem, button):
        bundled = CHARACTERS / "l2d" / "l2d-thumbs" / f"{stem}.webp"
        cached = CHARACTERS / "l2d" / "l2d-thumbs" / bundled.name
        for path in (bundled, cached):
            if path.is_file():
                button.setIcon(variant_icon(path))
                if not button.icon().isNull():
                    return
        button.setIcon(menu_icon("people"))

        def ready(path, error):
            if not error and self.variant_rows.get(stem) is button:
                button.setIcon(variant_icon(path))

        url = f"{uttu.ART}/headicon_small/{stem}.webp"
        submit(lambda: uttu.download(url, cached), ready)

    def apply_variant(self, character, ident, button):
        if (character == "marsha" and ident in MODELS) or character_assets.variant_present(ident, CHARACTERS):
            self.select_model(ident)
            return
        request = self.variant_request = object()
        button.setEnabled(False)
        button.setText("正在下载…")

        def finished(path, error):
            if self.variant_request is not request or self.state.get("character") != character:
                return
            self.variant_request = None
            if error:
                self.populate_drawer()
                self.drawer_status.setText("造型下载失败，可重试")
                self.drawer_status.show()
                self.position_menu()
            else:
                self.select_model(ident)

        submit(lambda: uttu.variant_resource(ident, CHARACTERS), finished)

    def toggle_drawer(self):
        opening = self.drawer.isHidden()
        if opening:
            self.populate_drawer()
        self.navigation["l2d"].setChecked(opening)
        self.drawer.setVisible(opening)
        self.position_menu()


def ensure_runtime_ready(attempts=4):
    """Fetch the browser runtimes on first launch without blocking silently.

    Shows a small window with a progress bar. A failed download is retried a
    few times on its own before giving up. Returns True when every runtime is
    in place.
    """
    if character_assets.runtime_present(CHARACTERS):
        return True

    from time import sleep

    window = QWidget(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                     | Qt.WindowType.WindowStaysOnTopHint)
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    window.setFixedSize(380, 150)
    panel = QWidget(window)
    panel.setObjectName("runtimeCard")
    panel.setGeometry(0, 0, 380, 150)
    panel.setStyleSheet(
        "#runtimeCard { background:#201c19; border:1px solid #957354; border-radius:4px; }"
        "QLabel { color:#f4ead9; font-family:'Noto Serif SC'; font-size:13px;"
        "  background:transparent; }"
        "QLabel#rtTitle { color:#edc4a0; font-family:'Noto Serif SC'; font-size:15px;"
        "  background:#2b241f; border-bottom:1px solid #bd8654; padding:0 12px; }"
        "QLabel#rtHint { color:#b6a692; font-family:'Noto Serif SC'; font-size:11px; }"
        "QProgressBar {"
        "  border:1px solid #675143; border-radius:3px; background:#282522;"
        "  height:8px; text-align:center; color:transparent;"
        "}"
        "QProgressBar::chunk { background:#bd8654; border-radius:2px; }"
    )
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)

    title = QLabel("正在准备角色运行库")
    title.setObjectName("rtTitle")
    title.setFixedHeight(40)
    title.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    layout.addWidget(title)

    body = QVBoxLayout()
    body.setContentsMargins(16, 12, 16, 14)
    body.setSpacing(8)
    layout.addLayout(body)

    status = QLabel("即将开始下载…")
    status.setWordWrap(True)
    body.addWidget(status)

    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setValue(0)
    body.addWidget(bar)

    hint = QLabel("首次启动需要下载约 1.4 MB，仅此一次")
    hint.setObjectName("rtHint")
    body.addWidget(hint)

    area = QApplication.primaryScreen().availableGeometry()
    window.move(area.center().x() - 190, area.center().y() - 75)
    window.show()

    def pump():
        QApplication.processEvents()

    for attempt in range(1, attempts + 1):
        def report(message, current=attempt):
            prefix = "" if current == 1 else f"第 {current} 次尝试 · "
            status.setText(prefix + message)
            pump()

        def progress(done, total):
            bar.setValue(int(done * 100 / total) if total else 100)
            pump()

        try:
            bar.setValue(0)
            character_assets.download_runtime(CHARACTERS, report, progress)
            status.setText("运行库已就绪")
            bar.setValue(100)
            pump()
            QApplication.processEvents()
            window.close()
            return True
        except (OSError, ValueError):
            if attempt >= attempts:
                break
            bar.setValue(0)
            hint.setText(f"第 {attempt} 次下载失败，{2 * attempt} 秒后自动重试…")
            pump()
            # Sleep in slices so the window keeps repainting while we wait.
            for _ in range(2 * attempt * 10):
                QApplication.processEvents()
                sleep(0.1)
            hint.setText("首次启动需要下载约 1.4 MB，仅此一次")

    window.close()
    return False


if __name__ == "__main__":
    set_app_user_model_id()
    if "--software-gpu" in sys.argv:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--enable-unsafe-swiftshader --ignore-gpu-blocklist --use-angle=swiftshader"
    elif "--native-gpu" in sys.argv:
        flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "").split()
        software_flags = {"--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--use-angle=swiftshader"}
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flag for flag in flags if flag not in software_flags)
    app = QApplication(sys.argv)
    app.setApplicationName("1999Desk")
    app.setApplicationVersion(diagnostics.VERSION)
    app.setQuitOnLastWindowClosed(False)

    server, existing = acquire_single_instance()
    if existing is not None or server is None:
        # Another instance is already running; it has been asked to come forward.
        sys.exit(0)

    if not ensure_runtime_ready():
        QMessageBox.warning(
            None, "1999Desk",
            "角色运行库下载失败，角色将无法显示。\n\n"
            "请检查网络后重新启动，或按 README 的「可选角色运行库」手动放置。",
        )

    # First run: let the user pick a character instead of assuming one.
    mark = first_run_mark()
    picked, picked_record = None, None
    if not mark.is_file():
        picked, picked_record = first_run.ask_first_character(CHARACTERS)

    desk = Desk("--preview" in sys.argv)

    if picked:
        if picked_record:
            desk.state.setdefault("characters", {})[picked] = picked_record
        desk.use_character(picked)
        desk.save_scene()
        # Only record the picker as done once a character was actually chosen,
        # otherwise a launch that never showed it would suppress it forever.
        try:
            mark.parent.mkdir(parents=True, exist_ok=True)
            mark.write_text("1", encoding="utf-8")
        except OSError:
            pass

    def activated():
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            connection.readAll()
            connection.disconnectFromServer()
        if desk.isMinimized():
            desk.showNormal()
        desk.raise_()
        desk.activateWindow()
        desk.show_menu()

    server.newConnection.connect(activated)
    result = app.exec()
    if result == 77 and "--software-gpu" not in sys.argv:
        import subprocess
        server.close()
        subprocess.Popen([sys.executable, str(ROOT / "desk.py"), *sys.argv[1:], "--software-gpu"],
                         cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
        result = 0
    sys.exit(result)


