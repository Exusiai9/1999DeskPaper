"""Use physical Win32 coordinates throughout, including mixed-DPI desktops."""
import ctypes as C
from ctypes import wintypes as W
from PySide6.QtCore import QRect
from PySide6.QtGui import QRegion

user = C.WinDLL("user32")
dwm = C.WinDLL("dwmapi")
dwm.DwmGetWindowAttribute.argtypes = (W.HWND, W.DWORD, C.c_void_p, W.DWORD)
user.GetWindowLongW.argtypes = (W.HWND, C.c_int)
user.GetClassNameW.argtypes = (W.HWND, W.LPWSTR, C.c_int)
user.GetWindowRect.argtypes = (W.HWND, C.POINTER(W.RECT))
user.IsWindowVisible.argtypes = user.IsIconic.argtypes = (W.HWND,)
callback = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
user.EnumWindows.argtypes = (callback, W.LPARAM)


def battery():
    status = (C.c_ubyte * 12)()
    return bool(C.windll.kernel32.GetSystemPowerStatus(C.byref(status)) and status[0] == 0)


def rect(r):
    return QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)


def covered(windows):
    remaining = QRegion()
    for window in windows:
        bounds = W.RECT()
        if not user.GetWindowRect(int(window.winId()), C.byref(bounds)):
            return False
        remaining |= QRegion(rect(bounds))
    if remaining.isEmpty():
        return False

    @callback
    def visit(hwnd, _):
        nonlocal remaining
        if not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd):
            return True
        name = C.create_unicode_buffer(128)
        user.GetClassNameW(hwnd, name, len(name))
        if name.value in ("Progman", "WorkerW"):
            return True
        taskbar = name.value in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")
        if not taskbar and user.GetWindowLongW(hwnd, -20) & (0x80000 | 0x20 | 0x80):
            return True  # layered, transparent or tool window
        cloak = W.DWORD()
        if not dwm.DwmGetWindowAttribute(hwnd, 14, C.byref(cloak), 4) and cloak.value:
            return True
        bounds = W.RECT()
        if dwm.DwmGetWindowAttribute(hwnd, 9, C.byref(bounds), C.sizeof(bounds)):
            if not user.GetWindowRect(hwnd, C.byref(bounds)):
                return True
        remaining -= QRegion(rect(bounds))
        return not remaining.isEmpty()

    user.EnumWindows(visit, 0)
    return remaining.isEmpty()
