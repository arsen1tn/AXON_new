"""Types text into the window used last before A.X.O.N. (Windows only)."""
import ctypes, time
from ctypes import wintypes

def target_window():
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = u.GetTopWindow.restype = u.GetWindow.restype = wintypes.HWND
    u.GetTopWindow.argtypes = u.IsWindowVisible.argtypes = u.IsIconic.argtypes = [wintypes.HWND]
    u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetForegroundWindow.argtypes = [wintypes.HWND]

    def title(h):
        buf = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(h, buf, 256)
        return buf.value

    def usable(h):
        cloaked = ctypes.c_int()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(h), 14, ctypes.byref(cloaked), 4)
        return (u.IsWindowVisible(h) and not u.IsIconic(h) and not cloaked.value
                and not u.GetWindowLongW(h, -20) & 0x88  # topmost overlays and tool windows
                and title(h) not in ("", "Program Manager") and not title(h).startswith("A.X.O.N"))

    h = u.GetForegroundWindow()
    if not (h and usable(h)):
        h = u.GetTopWindow(None)
        while h and not usable(h):
            h = u.GetWindow(h, 2)
    if not h:
        return None
    u.SetForegroundWindow(h)
    time.sleep(0.3)
    return title(h) if u.GetForegroundWindow() == h else None

def send(text, expression):
    """Returns the window title, or None if no window could be focused. Never presses Enter."""
    from pynput.keyboard import Controller, Key
    title = target_window()
    if title:
        keys = Controller()
        if expression and ("алькулятор" in title or "alculator" in title):
            keys.tap(Key.esc)
            text += "="
        keys.type(text)
    return title
