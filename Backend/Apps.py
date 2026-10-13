# -*- coding: utf-8 -*-
"""Installed-application index (Start Menu shortcuts, Store/UWP apps, registered exe paths).

`resolve("photoshop")` returns the real app or None - so the assistant never claims to open something that
isn't installed.
"""
import difflib
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from Backend.Config import log

IS_WIN = sys.platform == "win32"
_idx, _ts, _lock, _building = [], 0.0, threading.Lock(), False
_SKIP = re.compile(r"uninstall|readme|release notes|license|documentation|user guide|\bhelp\b|website|web site|manual|changelog|"
                   r"visit |support|troubleshoot|repair", re.I)


def _norm(s):
    s = re.sub(r"\(.*?\)", " ", s.lower())
    s = re.sub(r"\b(microsoft|google|adobe|the|app|application|desktop|2\d{3})\b", " ", s)
    return " ".join(re.findall(r"[a-z0-9\+\#]+", s))


def _start_menu():
    out = []
    roots = [os.path.join(os.environ.get("ProgramData", ""), r"Microsoft\Windows\Start Menu\Programs"),
             os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs")]
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dp, _, files in os.walk(root):
            for f in files:
                if f.lower().endswith(".lnk"):
                    name = f[:-4]
                    if not _SKIP.search(name):
                        out.append({"name": name, "kind": "file", "target": os.path.join(dp, f)})
    return out


def _uwp():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
                           capture_output=True, text=True, timeout=20, creationflags=0x08000000)
        import json
        data = json.loads(r.stdout) if r.stdout.strip() else []
        data = data if isinstance(data, list) else [data]
        return [{"name": d["Name"], "kind": "appsfolder", "target": d["AppID"]} for d in data if d.get("Name") and d.get("AppID")
                and not _SKIP.search(d["Name"])]
    except Exception as e:
        log.info("Get-StartApps failed: %s", e)
        return []


def _app_paths():
    out = []
    try:
        import winreg
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                k = winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths")
            except OSError:
                continue
            for i in range(winreg.QueryInfoKey(k)[0]):
                try:
                    n = winreg.EnumKey(k, i)
                    path = winreg.QueryValue(k, n).strip('"')
                    if n.lower().endswith(".exe") and os.path.exists(path):
                        out.append({"name": n[:-4], "kind": "file", "target": path})
                except OSError:
                    continue
    except Exception:
        pass
    return out


def _build():
    global _idx, _ts, _building
    try:
        items = []
        if IS_WIN:
            items = _start_menu() + _uwp() + _app_paths()
        elif sys.platform == "darwin":
            for d in ("/Applications", "/System/Applications"):
                if os.path.isdir(d):
                    items += [{"name": f[:-4], "kind": "mac", "target": os.path.join(d, f)} for f in os.listdir(d) if f.endswith(".app")]
        seen, out = set(), []
        for it in items:
            key = _norm(it["name"])
            if key and key not in seen:
                seen.add(key)
                it["key"] = key
                out.append(it)
        _idx, _ts = out, time.time()
        log.info("app index built: %d apps", len(out))
    finally:
        _building = False


def warm(force=False):
    """Build the index in the background (called at startup)."""
    global _building
    if _building or (not force and _idx and time.time() - _ts < 600):
        return
    _building = True
    threading.Thread(target=_build, daemon=True, name="app-index").start()


def index():
    if not _idx or time.time() - _ts > 900:
        warm()
    end = time.time() + 12
    while not _idx and _building and time.time() < end:    # first use: wait for the index
        time.sleep(0.1)
    return _idx


def _score(q, key):
    if q == key:
        return 1.0
    qt, kt = q.split(), key.split()
    if key.startswith(q) or q.startswith(key):
        return 0.93
    if qt and all(any(t == k or k.startswith(t) for k in kt) for t in qt):
        return 0.9
    if q in key:
        return 0.86
    return difflib.SequenceMatcher(None, q, key).ratio() * 0.95


_ALIAS = {"vs code": "visual studio code", "vscode": "visual studio code", "code": "visual studio code", "ms word": "word",
          "ms excel": "excel", "ms powerpoint": "powerpoint", "ppt": "powerpoint", "ps": "photoshop", "cmd": "command prompt",
          "browser": "chrome", "files": "file explorer", "teams": "microsoft teams", "obs": "obs studio"}


def resolve(query: str, threshold=0.74):
    """Return (entry, score) for the best installed app, or (None, best_score)."""
    q = _norm(query)
    if not q:
        return None, 0.0
    q = _ALIAS.get(q, q)
    best, bs = None, 0.0
    for it in index():
        s = _score(q, it["key"])
        if s > bs:
            best, bs = it, s
    return (best, bs) if bs >= threshold else (None, bs)


def suggest(query: str, n=3):
    q = _norm(query)
    scored = sorted(((_score(q, it["key"]), it["name"]) for it in index()), reverse=True)[:n]
    return [name for s, name in scored if s >= 0.62]


def launch(entry) -> tuple:
    """Start the app. Returns (ok, message)."""
    try:
        if entry["kind"] == "appsfolder":
            os.startfile("shell:AppsFolder\\" + entry["target"])
        elif entry["kind"] == "mac":
            subprocess.Popen(["open", entry["target"]])
        else:
            os.startfile(entry["target"])
        return True, f"Launched {entry['name']}"
    except Exception as e:
        return False, f"Windows refused to start {entry['name']}: {e}"
