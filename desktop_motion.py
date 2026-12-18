"""Windows input and power events shared by all wallpaper views."""
import ctypes as C
import sys
import visibility
from ctypes import wintypes as W
from time import monotonic

from PySide6.QtCore import QAbstractNativeEventFilter, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication


class MonitorInfo(C.Structure):
    _fields_ = [("cbSize", W.DWORD), ("monitor", W.RECT),
                ("work", W.RECT), ("flags", W.DWORD)]


class DesktopMotion(QAbstractNativeEventFilter):
    HOTKEY = 0x1999

    def __init__(self, desk):
        super().__init__()
        self.desk = desk
        self.last_voice = self.last_input = monotonic()
        self.locked = self.paused = False
        self.fps = 30
        self.saving = False
        self.retry_pending = False
        self.hot_since = None
        self.previous = None
        self.next_pointer_check = 0
        self.pointer_on_desktop = False
        self.user = user = C.WinDLL("user32")
        user.GetForegroundWindow.restype = W.HWND
        user.GetClassNameW.argtypes = (W.HWND, W.LPWSTR, C.c_int)
        user.GetClientRect.argtypes = (W.HWND, C.POINTER(W.RECT))
        user.ClientToScreen.argtypes = (W.HWND, C.POINTER(W.POINT))
        user.MonitorFromWindow.argtypes = (W.HWND, W.DWORD)
        user.MonitorFromWindow.restype = W.HANDLE
        user.GetMonitorInfoW.argtypes = (W.HANDLE, C.POINTER(MonitorInfo))
        user.RegisterHotKey.argtypes = (W.HWND, C.c_int, W.UINT, W.UINT)
        user.UnregisterHotKey.argtypes = (W.HWND, C.c_int)
        self.wts = C.WinDLL("wtsapi32")
        self.wts.WTSRegisterSessionNotification.argtypes = (W.HWND, W.DWORD)
        self.wts.WTSUnRegisterSessionNotification.argtypes = (W.HWND,)
        self.hwnd = int(desk.winId())
        self.session_events = self.wts.WTSRegisterSessionNotification(self.hwnd, 0)
        # Register on the GUI thread, independent of Explorer reparenting.
        self.hotkey = ""
        for modifiers, key, label in (
                (0x0003, ord("D"), "Ctrl+Alt+D"),
                (0x0007, ord("D"), "Ctrl+Alt+Shift+D"),
                (0x0006, 0x79, "Ctrl+Shift+F10")):
            if user.RegisterHotKey(None, self.HOTKEY, modifiers | 0x4000, key):
                self.hotkey = label
                break
        app = QApplication.instance()
        app.installNativeEventFilter(self)
        app.aboutToQuit.connect(self.close)
        self.cursor_timer = QTimer(desk)
        self.cursor_timer.timeout.connect(self.sample)
        self.cursor_timer.start(33)
        self.power_timer = QTimer(desk)
        self.power_timer.timeout.connect(self.check_power)
        self.power_timer.start(800)

    def close(self):
        QApplication.instance().removeNativeEventFilter(self)
        if self.hotkey:
            self.user.UnregisterHotKey(None, self.HOTKEY)
        if self.session_events:
            self.wts.WTSUnRegisterSessionNotification(self.hwnd)

    def nativeEventFilter(self, event_type, message):
        msg = W.MSG.from_address(int(message))
        if msg.message == 0x0312 and not msg.hWnd and msg.wParam == self.HOTKEY and self.hotkey:
            QTimer.singleShot(0, self.desk, self.desk.toggle_menu)
            return True, 0
        if msg.message == 0x02B1 and msg.hWnd == self.hwnd and msg.wParam in (7, 8):
            self.locked = msg.wParam == 7
            QTimer.singleShot(0, self.desk, self.check_power)
        return False, 0

    def fullscreen(self):
        user = self.user
        hwnd = user.GetForegroundWindow()
        if not hwnd or hwnd == self.hwnd:
            return False
        name = C.create_unicode_buffer(128)
        user.GetClassNameW(hwnd, name, len(name))
        if name.value in self.desk.click_input.DESKTOP_CLASSES:
            return False
        info = MonitorInfo(C.sizeof(MonitorInfo))
        client, origin = W.RECT(), W.POINT()
        if not (user.GetMonitorInfoW(user.MonitorFromWindow(hwnd, 2), C.byref(info))
                and user.GetClientRect(hwnd, C.byref(client))
                and user.ClientToScreen(hwnd, C.byref(origin))):
            return False
        screen = info.monitor
        return (origin.x <= screen.left and origin.y <= screen.top
                and origin.x + client.right >= screen.right
                and origin.y + client.bottom >= screen.bottom)

    def windows(self):
        yield self.desk
        if self.desk.second and self.desk.second.ready:
            yield self.desk.second

    @staticmethod
    def broadcast(window, script):
        window.stage.page().runJavaScript(script)
        overlay = getattr(window, "character_overlay", None)
        if overlay and overlay.ready:
            overlay.view.page().runJavaScript(script)

    def set_fps(self, fps):
        if self.fps == fps:
            return
        self.fps = fps
        for window in self.windows():
            self.broadcast(window, f"window.setDeskFPS?.({fps})")

    def interaction(self):
        self.last_input = monotonic()
        self.set_fps(30 if self.saving else 60)

    def retry_gpu(self, failed):
        if failed and not self.retry_pending:
            self.retry_pending = True
            QApplication.exit(77)

    def check_power(self):
        desk = self.desk
        full = not self.locked and self.fullscreen()
        desk.atmosphere.power = self.locked or (full and desk.atmosphere.cfg["pause_full"])
        self.saving = desk.motion["battery_saver"] and visibility.battery()
        paused = self.locked or desk.motion["manual_pause"] or (desk.motion["fullscreen_pause"] and full)
        if (not paused and not full and desk.attached and desk.motion["coverage_pause"]
                and not desk.state.get("character_topmost") and not QApplication.activeModalWidget()):
            paused = visibility.covered(self.windows())
        idle = monotonic() - self.last_input
        self.set_fps((30 if self.saving else 60) if idle < 1.6 else
                     15 if self.saving or idle >= 15 else 30)
        if "--software-gpu" not in sys.argv and not self.retry_pending and not paused:
            for window in self.windows():
                views = [window.stage]
                overlay = getattr(window, "character_overlay", None)
                if overlay and overlay.ready:
                    views.append(overlay.view)
                for view in views:
                    view.page().runJavaScript("!!window.gpuFailed", self.retry_gpu)
        if paused != self.paused:
            self.paused = paused
            self.previous = self.hot_since = None
            self.last_input = monotonic()
            if paused:
                self.cursor_timer.stop()
                desk.audio_follow.timer.stop()
                desk.hide_menu()
            else:
                self.cursor_timer.start()
                if desk.audio_follow.config["enabled"]:
                    desk.audio_follow.start()
            for window in self.windows():
                self.broadcast(window, "window.setMotionPaused?.(%d)" % paused)
                self.sync_clicks(window)
        if paused and desk.menu.isVisible() and not self.locked:
            self.poll_menu(QCursor.pos(), monotonic())
        now = monotonic()
        voice_interval = desk.motion["random_voice_interval"]
        if paused or desk.atmosphere.power or desk.state.get("character_hidden"):
            self.last_voice = now
        elif voice_interval > 0 and now - self.last_voice >= voice_interval:
            self.last_voice = now
            if not desk.menu.isVisible() and not QApplication.activeModalWidget() and desk.current_stem():
                desk.random_voice()
                return
        interval = desk.motion["idle_motion_interval"]
        if (interval and not paused and monotonic() - self.last_input >= interval
                and not desk.menu.isVisible() and not QApplication.activeModalWidget()):
            self.last_input = monotonic()
            desk.ambient_motion()

    def sync_clicks(self, window):
        clicks = window.click_input
        if self.paused or self.desk.state.get("click_through"):
            clicks.timer.stop()
            clicks.press = None
        elif not clicks.timer.isActive():
            clicks.was_down = bool(clicks.user.GetAsyncKeyState(1) & 0x8000)
            clicks.timer.start()

    def sample(self):
        desk = self.desk
        pos = QCursor.pos()
        now = monotonic()
        if pos != self.previous and now >= self.next_pointer_check:
            self.next_pointer_check = now + 0.18
            self.pointer_on_desktop = (not desk.attached or desk.state.get("character_topmost")
                                       or desk.click_input.over_desktop())
        if pos != self.previous and self.pointer_on_desktop:
            self.previous = pos
            self.interaction()
            if desk.motion["parallax_enabled"] or desk.motion["look_at_enabled"]:
                for window in self.windows():
                    stage = window.stage
                    local = stage.mapFromGlobal(pos)
                    active = stage.rect().contains(local)
                    if not active and not getattr(window, "had_pointer", False):
                        continue
                    window.had_pointer = active
                    x = 2 * local.x() / max(1, stage.width()) - 1
                    y = 2 * local.y() / max(1, stage.height()) - 1
                    self.broadcast(window, f"window.setPointer?.({x:.5f},{y:.5f},{int(active)})")
        self.previous = pos
        self.poll_menu(pos, now)

    def poll_menu(self, pos, now):
        desk = self.desk
        if QApplication.activeModalWidget() or QApplication.activePopupWidget():
            self.hot_since = None
            desk.hide_at = now + 1.3
            return
        screen = QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry()
        corner = (desk.motion["edge_hover_enabled"] and area.contains(pos)
                  and area.right() - pos.x() < 28 and pos.y() - area.top() < 28)
        if desk.menu.isVisible():
            if corner or desk.menu.frameGeometry().adjusted(-8, -8, 8, 8).contains(pos):
                desk.hide_at = now + 1.3
                if desk.fade.endValue() == 0.0 and not desk.dismissed:
                    desk.fade_menu(1.0)
            elif now > desk.hide_at and not QApplication.mouseButtons():
                desk.hide_menu()
        elif corner:
            if self.hot_since is None:
                self.hot_since = now
            elif now - self.hot_since >= 0.22 and desk.click_input.over_desktop():
                desk.show_menu(manual=False)
                self.hot_since = None
        else:
            self.hot_since = None
