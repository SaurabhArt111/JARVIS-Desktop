# -*- coding: utf-8 -*-
"""Multi-display aware window control (Windows, via ctypes - no extra packages).

Capabilities: list displays / windows, focus, minimise, maximise, restore, snap,
move to another display, show desktop, alt-tab, virtual desktops, graceful close.
There is intentionally NO delete/kill capability: closing sends WM_CLOSE, which
lets the app ask "save changes?" itself.
"""
import difflib
import os
import sys
import time
from dataclasses import dataclass, field

IS_WIN = sys.platform == "win32"
UNSUPPORTED = "Window and display control currently works on Windows only."

if IS_WIN:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi
    kernel32 = ctypes.windll.kernel32
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT),
                    ("dwFlags", wintypes.DWORD), ("szDevice", ctypes.c_wchar * 32)]

    SW_MINIMIZE, SW_MAXIMIZE, SW_RESTORE, SW_SHOWNOACTIVATE = 6, 3, 9, 4
    WM_CLOSE = 0x0010
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080
    DWMWA_CLOAKED = 14
    SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010
    VK_MENU, VK_LWIN, VK_CONTROL, VK_TAB, VK_D, VK_LEFT, VK_RIGHT = 0x12, 0x5B, 0x11, 0x09, 0x44, 0x25, 0x27
    KEYUP = 0x0002

# Titles that are never offered/controlled (shell + this app's own windows)
_IGNORE_TITLES = {"program manager", "windows input experience",
                  "microsoft text input application"}
_OWN_MARKERS = ("jarvis hud", "jarvis island")


@dataclass
class Monitor:
    index: int           # 1-based, left-to-right
    name: str
    x: int
    y: int
    w: int
    h: int
    wx: int              # work area (excludes taskbar)
    wy: int
    ww: int
    wh: int
    primary: bool = False

    def label(self):
        return f"Display {self.index}" + (" (main)" if self.primary else "")


@dataclass
class Win:
    hwnd: int
    title: str
    process: str
    pid: int
    monitor: int = 1
    minimized: bool = False
    maximized: bool = False
    active: bool = False
    rect: tuple = field(default_factory=tuple)


# ---------------------------------------------------------------- displays
def list_monitors():
    if not IS_WIN:
        return []
    found = []

    MonitorEnumProc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                         ctypes.POINTER(RECT), wintypes.LPARAM)

    def cb(hmon, hdc, lprc, lparam):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        user32.GetMonitorInfoW(hmon, ctypes.byref(info))
        m, w = info.rcMonitor, info.rcWork
        found.append(Monitor(0, info.szDevice, m.left, m.top, m.right - m.left, m.bottom - m.top,
                             w.left, w.top, w.right - w.left, w.bottom - w.top, bool(info.dwFlags & 1)))
        return 1

    user32.EnumDisplayMonitors(0, 0, MonitorEnumProc(cb), 0)
    found.sort(key=lambda m: (m.x, m.y))
    for i, m in enumerate(found, 1):
        m.index = i
    return found


def monitor_for_rect(l, t, r, b, monitors=None):
    monitors = monitors or list_monitors()
    if not monitors:
        return None
    cx, cy = (l + r) // 2, (t + b) // 2
    for m in monitors:
        if m.x <= cx < m.x + m.w and m.y <= cy < m.y + m.h:
            return m
    return min(monitors, key=lambda m: abs(m.x + m.w // 2 - cx) + abs(m.y + m.h // 2 - cy))


# ----------------------------------------------------------------- windows
def _title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _proc(pid):
    try:
        import psutil
        return psutil.Process(pid).name()
    except Exception:
        return ""


def _cloaked(hwnd):
    v = wintypes.DWORD(0)
    try:
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        return False
    return bool(v.value)


def list_windows(include_minimized=True):
    if not IS_WIN:
        return []
    monitors = list_monitors()
    fg = user32.GetForegroundWindow()
    out = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        title = _title(hwnd)
        if not title or title.lower() in _IGNORE_TITLES or any(t in title.lower() for t in _OWN_MARKERS):
            return True
        if user32.GetWindow(hwnd, 4):  # owned window (dialogs etc.)
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        if _cloaked(hwnd):
            return True
        mini = bool(user32.IsIconic(hwnd))
        if mini and not include_minimized:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        r = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        mon = monitor_for_rect(r.left, r.top, r.right, r.bottom, monitors)
        out.append(Win(hwnd, title, _proc(pid.value), pid.value, mon.index if mon else 1, mini,
                       bool(user32.IsZoomed(hwnd)), hwnd == fg, (r.left, r.top, r.right, r.bottom)))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return out


def active_window():
    if not IS_WIN:
        return None
    h = user32.GetForegroundWindow()
    for w in list_windows():
        if w.hwnd == h:
            return w
    return None


_ALIASES = {
    "chrome": ["chrome", "google chrome"], "edge": ["msedge", "edge", "microsoft edge"],
    "firefox": ["firefox"], "code": ["code", "visual studio code", "vscode"], "vscode": ["code", "visual studio code"],
    "vs code": ["code", "visual studio code"], "notepad": ["notepad"], "explorer": ["explorer", "file explorer"],
    "files": ["explorer", "file explorer"], "file explorer": ["explorer"], "terminal": ["windowsterminal", "cmd", "powershell"],
    "spotify": ["spotify"], "whatsapp": ["whatsapp"], "telegram": ["telegram"], "word": ["winword", "word"],
    "excel": ["excel"], "powerpoint": ["powerpnt", "powerpoint"], "discord": ["discord"], "teams": ["teams", "ms-teams"],
    "slack": ["slack"], "vlc": ["vlc"], "settings": ["settings", "systemsettings"], "calculator": ["calculator", "calc"],
}


def find_window(query, windows=None):
    """Fuzzy-match a spoken name to a window (title or process name)."""
    windows = windows if windows is not None else list_windows()
    q = (query or "").lower().strip()
    for junk in ("the ", "my ", "window", "app", "application"):
        q = q.replace(junk, " ")
    q = " ".join(q.split())
    if not q:
        return None
    needles = _ALIASES.get(q, [q])
    for n in needles:
        for w in windows:
            if n in w.process.lower().replace(".exe", "") or n in w.title.lower():
                return w
    names = {w.hwnd: (w.process.lower().replace(".exe", ""), w.title.lower()) for w in windows}
    best, score = None, 0.0
    for w in windows:
        for cand in names[w.hwnd]:
            s = difflib.SequenceMatcher(None, q, cand).ratio()
            if s > score:
                best, score = w, s
    return best if score >= 0.62 else None


def _tap(vk, up=True):
    user32.keybd_event(vk, 0, 0, 0)
    if up:
        user32.keybd_event(vk, 0, KEYUP, 0)


def focus(hwnd):
    if not IS_WIN:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Alt-key tap lets SetForegroundWindow succeed from a background process
    _tap(VK_MENU)
    fg = user32.GetForegroundWindow()
    cur = kernel32.GetCurrentThreadId()
    tgt = user32.GetWindowThreadProcessId(fg, None)
    try:
        if tgt and tgt != cur:
            user32.AttachThreadInput(cur, tgt, True)
        user32.BringWindowToTop(hwnd)
        ok = bool(user32.SetForegroundWindow(hwnd))
    finally:
        if tgt and tgt != cur:
            user32.AttachThreadInput(cur, tgt, False)
    return ok or user32.GetForegroundWindow() == hwnd


def minimize(hwnd):
    return bool(user32.ShowWindow(hwnd, SW_MINIMIZE)) if IS_WIN else False


def maximize(hwnd):
    return bool(user32.ShowWindow(hwnd, SW_MAXIMIZE)) if IS_WIN else False


def restore(hwnd):
    return bool(user32.ShowWindow(hwnd, SW_RESTORE)) if IS_WIN else False


def close_window(hwnd):
    """Graceful close (WM_CLOSE). The app may still ask to save first."""
    if not IS_WIN:
        return False
    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    return True


def _window_monitor(hwnd):
    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return monitor_for_rect(r.left, r.top, r.right, r.bottom)


def move_to_monitor(hwnd, index, keep_maximized=True):
    if not IS_WIN:
        return False, UNSUPPORTED
    mons = list_monitors()
    if not mons:
        return False, "I couldn't read your display layout."
    if index < 1 or index > len(mons):
        return False, f"You only have {len(mons)} display{'s' if len(mons) != 1 else ''}."
    dst = mons[index - 1]
    src = _window_monitor(hwnd) or dst
    was_max = bool(user32.IsZoomed(hwnd))
    if user32.IsIconic(hwnd) or was_max:
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.05)
    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    # keep relative position/size inside the work area, scaled to the new display
    rx = (r.left - src.wx) / max(src.ww, 1)
    ry = (r.top - src.wy) / max(src.wh, 1)
    sx, sy = dst.ww / max(src.ww, 1), dst.wh / max(src.wh, 1)
    nw, nh = min(int(w * sx), dst.ww), min(int(h * sy), dst.wh)
    nx = dst.wx + max(0, min(int(rx * dst.ww), dst.ww - nw))
    ny = dst.wy + max(0, min(int(ry * dst.wh), dst.wh - nh))
    user32.SetWindowPos(hwnd, 0, nx, ny, nw, nh, SWP_NOZORDER | SWP_NOACTIVATE)
    if was_max and keep_maximized:
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
    return True, dst.label()


def snap(hwnd, where):
    """where: left, right, top, bottom, full, top-left, top-right, bottom-left, bottom-right, center."""
    if not IS_WIN:
        return False, UNSUPPORTED
    mon = _window_monitor(hwnd)
    if not mon:
        return False, "I couldn't find which display the window is on."
    X, Y, W, H = mon.wx, mon.wy, mon.ww, mon.wh
    hw, hh = W // 2, H // 2
    table = {
        "left": (X, Y, hw, H), "right": (X + hw, Y, W - hw, H),
        "top": (X, Y, W, hh), "bottom": (X, Y + hh, W, H - hh),
        "top-left": (X, Y, hw, hh), "top-right": (X + hw, Y, W - hw, hh),
        "bottom-left": (X, Y + hh, hw, H - hh), "bottom-right": (X + hw, Y + hh, W - hw, H - hh),
        "center": (X + W // 6, Y + H // 8, W * 2 // 3, H * 3 // 4),
    }
    if where == "full":
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        return True, "full screen"
    if where not in table:
        return False, "I can snap left, right, top, bottom, a corner, center or full."
    if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.05)
    x, y, w, h = table[where]
    user32.SetWindowPos(hwnd, 0, x, y, w, h, SWP_NOZORDER | SWP_NOACTIVATE)
    return True, where


# ----------------------------------------------------------- desktop keys
def show_desktop():
    if not IS_WIN:
        return False
    user32.keybd_event(VK_LWIN, 0, 0, 0); _tap(VK_D); user32.keybd_event(VK_LWIN, 0, KEYUP, 0)
    return True


def alt_tab():
    if not IS_WIN:
        return False
    user32.keybd_event(VK_MENU, 0, 0, 0); _tap(VK_TAB); user32.keybd_event(VK_MENU, 0, KEYUP, 0)
    return True


def virtual_desktop(direction="right"):
    if not IS_WIN:
        return False
    vk = VK_RIGHT if direction == "right" else VK_LEFT
    for k in (VK_LWIN, VK_CONTROL):
        user32.keybd_event(k, 0, 0, 0)
    _tap(vk)
    for k in (VK_CONTROL, VK_LWIN):
        user32.keybd_event(k, 0, KEYUP, 0)
    return True


def cursor_monitor():
    if not IS_WIN:
        return None
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return monitor_for_rect(pt.x, pt.y, pt.x, pt.y)
