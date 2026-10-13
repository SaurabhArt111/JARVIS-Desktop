# -*- coding: utf-8 -*-
"""System control: volume, brightness, media keys, screenshots, power-safe actions.

Nothing here deletes or shuts anything down. Lock and sleep are the only power
actions. All functions return (ok: bool, message: str).
"""
import datetime
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

from Backend.Config import log

IS_WIN = sys.platform == "win32"
if IS_WIN:
    import ctypes
    user32 = ctypes.windll.user32

VK = {"mute": 0xAD, "down": 0xAE, "up": 0xAF, "next": 0xB0, "prev": 0xB1, "stop": 0xB2, "playpause": 0xB3}


def _key(vk, times=1):
    for _ in range(times):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.02)


def _need_win():
    return False, "That system control is available on Windows only."


# ------------------------------------------------------------------ volume
def _endpoint():
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    from comtypes import CLSCTX_ALL
    dev = AudioUtilities.GetSpeakers()
    iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return ctypes.cast(iface, ctypes.POINTER(IAudioEndpointVolume))


def get_volume():
    """Return 0-100 or None."""
    if not IS_WIN:
        return None
    try:
        return round(_endpoint().GetMasterVolumeLevelScalar() * 100)
    except Exception:
        return None


def set_volume(level):
    if not IS_WIN:
        return _need_win()
    level = max(0, min(100, int(level)))
    try:
        ep = _endpoint()
        ep.SetMute(0, None)
        ep.SetMasterVolumeLevelScalar(level / 100.0, None)
        return True, f"Volume set to {level} percent."
    except Exception:
        # fallback without pycaw: each key press = 2%
        _key(VK["down"], 50)
        _key(VK["up"], level // 2)
        return True, f"Volume set to about {level} percent."


def change_volume(delta):
    if not IS_WIN:
        return _need_win()
    cur = get_volume()
    if cur is not None:
        return set_volume(cur + delta)
    _key(VK["up"] if delta > 0 else VK["down"], max(1, abs(delta) // 2))
    return True, "Volume turned up." if delta > 0 else "Volume turned down."


def get_mute():
    """True/False, or None if unknown."""
    if not IS_WIN:
        return None
    try:
        return bool(_endpoint().GetMute())
    except Exception:
        return None


def set_mute(muted: bool):
    if not IS_WIN:
        return _need_win()
    try:
        _endpoint().SetMute(1 if muted else 0, None)
        return True, "Muted." if muted else "Unmuted."
    except Exception:
        cur = get_mute()
        if cur is None or cur != muted:      # without pycaw we can only toggle
            _key(VK["mute"])
        return True, "Muted." if muted else "Unmuted."


def toggle_mute():
    if not IS_WIN:
        return _need_win()
    cur = get_mute()
    if cur is None:
        _key(VK["mute"])
        return True, "Mute toggled."
    return set_mute(not cur)


# -------------------------------------------------------------- brightness
def get_brightness():
    try:
        import screen_brightness_control as sbc
        v = sbc.get_brightness()
        return int(v[0] if isinstance(v, list) else v)
    except Exception:
        pass
    if IS_WIN:
        try:
            import pythoncom, wmi
            pythoncom.CoInitialize()
            return int(wmi.WMI(namespace="wmi").WmiMonitorBrightness()[0].CurrentBrightness)
        except Exception:
            return None
    return None


def set_brightness(level):
    level = max(0, min(100, int(level)))
    try:
        import screen_brightness_control as sbc
        sbc.set_brightness(level)
        return True, f"Brightness set to {level} percent."
    except Exception:
        pass
    if IS_WIN:
        try:
            import pythoncom, wmi
            pythoncom.CoInitialize()
            wmi.WMI(namespace="wmi").WmiMonitorBrightnessMethods()[0].WmiSetBrightness(level, 0)
            return True, f"Brightness set to {level} percent."
        except Exception as e:
            log.info("brightness failed: %s", e)
    return False, "I couldn't change the brightness. External monitors may need the screen-brightness-control package."


def change_brightness(delta):
    cur = get_brightness()
    if cur is None:
        return False, "I couldn't read the current brightness."
    return set_brightness(cur + delta)


# ------------------------------------------------------------------- media
def media(action):
    if not IS_WIN:
        return _need_win()
    names = {"playpause": "Play/pause sent.", "next": "Skipped to the next track.",
             "prev": "Back to the previous track.", "stop": "Media stopped."}
    _key(VK[action])
    return True, names[action]


# ----------------------------------------------------------------- screens
def screenshot(target="all", display=None, hwnd=None):
    """Save a NEW screenshot (never overwrites). target: all | display | window.
    Returns (ok, message, path)."""
    try:
        from PIL import ImageGrab
    except Exception:
        return False, "Screenshots need the Pillow package (pip install Pillow).", None
    tag, bbox = "", None
    try:
        from Backend import WindowControl as WC
        if target == "display" and display:
            mons = WC.list_monitors()
            if not mons or display > len(mons):
                return False, f"You only have {len(mons)} display{'s' if len(mons) != 1 else ''}.", None
            m = mons[display - 1]
            bbox, tag = (m.x, m.y, m.x + m.w, m.y + m.h), f"_display{display}"
        elif target == "window" and hwnd:
            bbox, tag = WC.visible_rect(hwnd), "_window"
    except Exception as e:
        log.info("screenshot target failed: %s", e)
    try:
        img = ImageGrab.grab(bbox=bbox, all_screens=True) if bbox else ImageGrab.grab(all_screens=True)
    except Exception as e:
        return False, f"I couldn't capture the screen: {e}", None
    folder = Path.home() / "Pictures" / "Screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"jarvis_{datetime.datetime.now():%Y%m%d_%H%M%S}{tag}.png"
    img.save(path)
    return True, f"Screenshot saved to {path}", str(path)


def get_clipboard_text():
    if IS_WIN:
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, text=True,
                               timeout=5, creationflags=0x08000000)
            return r.stdout.strip()
        except Exception:
            return None
    return None


def network_status():
    """(online, latency_ms, local_ip)"""
    import socket, requests
    ip = ""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]; s.close()
    except Exception:
        pass
    t0 = time.time()
    try:
        ok = requests.get("https://www.google.com/generate_204", timeout=4).status_code in (200, 204)
        return ok, int((time.time() - t0) * 1000), ip
    except Exception:
        return False, 0, ip


def lock():
    if IS_WIN:
        user32.LockWorkStation()
        return True, "Locking your PC."
    return _need_win()


def sleep_pc():
    if IS_WIN:
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return True, "Putting the PC to sleep."
    return _need_win()


def open_settings(page):
    if not IS_WIN:
        return _need_win()
    os.startfile(f"ms-settings:{page}")
    return True, f"Opened {page} settings."


# ------------------------------------------------------------------- status
def battery():
    b = psutil.sensors_battery()
    if not b:
        return None
    return {"percent": round(b.percent), "plugged": bool(b.power_plugged), "secs": b.secsleft}


def stats():
    vm = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage(os.path.abspath(os.sep))
        d = disk.percent
    except Exception:
        d = 0
    return {"cpu": psutil.cpu_percent(), "ram": vm.percent, "disk": d, "battery": battery()}


def gpu_percent():
    """NVIDIA GPU utilisation if nvidia-smi exists, else None (no fake data)."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=2,
                             creationflags=0x08000000 if IS_WIN else 0)
        if out.returncode == 0 and out.stdout.strip():
            return float(out.stdout.strip().splitlines()[0])
    except Exception:
        pass
    return None


# ------------------------------------------------------------ input helpers
def type_text(text):
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.write(text, interval=0.01)
    return True, f"Typed: {text}"


_KEYMAP = {"enter": "enter", "return": "enter", "escape": "esc", "esc": "esc", "tab": "tab", "space": "space",
           "backspace": "backspace", "up": "up", "down": "down", "left": "left", "right": "right",
           "home": "home", "end": "end", "page up": "pageup", "page down": "pagedown"}


def press_key(name):
    import pyautogui
    k = _KEYMAP.get(name.lower().strip())
    if not k:
        return False, f"I don't know the key '{name}'."
    pyautogui.press(k)
    return True, f"Pressed {k}."


def hotkey(*keys):
    import pyautogui
    pyautogui.hotkey(*keys)
    return True, "Done."


def scroll(direction, amount=600):
    import pyautogui
    pyautogui.scroll(amount if direction == "up" else -amount)
    return True, f"Scrolled {direction}."
