# -*- coding: utf-8 -*-
"""Central configuration: paths, .env access, logging.

Everything is resolved from the project root so the app works no matter which
folder it is launched from.
"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
DATA_DIR = ROOT / "Data"
CHATLOG_PATH = DATA_DIR / "ChatLog" / "ChatLog.json"
NOTES_DIR = DATA_DIR / "Notes"
CONTENT_DIR = DATA_DIR / "Content"
REMINDERS_PATH = DATA_DIR / "reminders.json"
SOUND_DIR = DATA_DIR / "Sound"          # generated speech (replies/ and reminders/ subfolders)
LOG_DIR = DATA_DIR / "Logs"
ICON_DIR = ROOT / "Frontend" / "Icons"
GRAPHICS_DIR = ROOT / "Frontend" / "Graphics"
VOICE_DIR = ROOT / "Frontend" / "Voice"

for _d in (DATA_DIR, CHATLOG_PATH.parent, NOTES_DIR, CONTENT_DIR, LOG_DIR, DATA_DIR / "Images", SOUND_DIR / "replies", SOUND_DIR / "reminders"):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULTS = {
    "Username": "Sir",
    "Assistantname": "Jarvis",
    "WakeWords": "jarvis,null",
    "WakeEngine": "auto",          # auto | porcupine | speech | off
    "Hotkey": "ctrl+alt+j",
    "LLMProvider": "groq",         # groq | ollama | openai
    "ModelName": "",                # empty = pick the best model your key can use
    "OllamaURL": "http://localhost:11434",
    "OllamaModel": "llama3.1",
    "OpenAIBaseURL": "https://api.openai.com/v1",
    "OpenAIModel": "gpt-4o-mini",
    "InputLanguage": "en",
    "AssistantVoice": "en-GB-RyanNeural",
    "SpeakReminders": "On",          # speak reminders and finished timers out loud
    "SpeakReplies": "Off",   # also speak replies to TYPED messages (voice requests are always spoken)
    "SoundNotifications": "On",
    "IslandEnabled": "On",
    "IslandMini": "On",             # the small always-visible pill (click = type, double-click = open the app)
    "OrbStyle": "Glass",            # Glass | Reactor | Particles | Aura  (the Home centre visual)
    "IslandTheme": "Black",         # Black (always dark, like iPhone) | Match app (follows Light / Dark)
    "IslandDisplay": "cursor",     # cursor | primary | 1 | 2 | ...
    "ThemeMode": "System",          # System | Light | Dark
    "Accent": "Blue",
    "AIMode": "auto",               # auto | cloud | local
    "ChatProvider": "auto",
    "DecisionProvider": "auto",
    "CohereModel": "",
    "MicEnabled": "On",
    "MicDevice": "",
    "STTEngine": "google",          # google | whisper
    "BrowserMode": "countdown",     # countdown | ask | direct
    "PreferredBrowser": "",
    "HotkeyType": "ctrl+alt+k",
    "FontSize": "Medium",
    "WeatherCity": "",
    "StartMinimized": "Off",
    "GreetOnStart": "On",           # a time-of-day hello when Jarvis starts ("Good morning, sir")
    "SpeakGreeting": "On",          # ... spoken out loud (never when started hidden in the tray)
    "AppIcon": "Orb",               # Orb (follows the Home orb) | Glass | Reactor | Particles | Aura | Custom
    "AppIconFile": "",              # the picture used by the Custom icon (stored in Data/Icons)
    "AppIconShape": "Square",       # Round | Square (rounded corners)
    "AppIconFollowAccent": "On",    # tint the icon with the accent colour
}

_logger = None


def get_logger() -> logging.Logger:
    global _logger
    if _logger:
        return _logger
    log = logging.getLogger("jarvis")
    log.setLevel(logging.INFO)
    if not log.handlers:
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        try:
            fh = RotatingFileHandler(LOG_DIR / "jarvis.log", maxBytes=1_000_000,
                                     backupCount=3, encoding="utf-8")
            fh.setFormatter(fmt)
            log.addHandler(fh)
        except Exception:
            pass
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        log.addHandler(sh)
    _logger = log
    return log


log = get_logger()

_cache = {"mtime": None, "values": {}}


def load() -> dict:
    """Return merged settings (defaults < .env). Re-read when the file changes."""
    try:
        mtime = ENV_PATH.stat().st_mtime if ENV_PATH.exists() else None
    except OSError:
        mtime = None
    if mtime != _cache["mtime"] or not _cache["values"]:
        raw = dotenv_values(ENV_PATH) if ENV_PATH.exists() else {}
        merged = dict(DEFAULTS)
        merged.update({k: v for k, v in raw.items() if v not in (None, "")})
        # keep keys that are intentionally blank (API keys etc.)
        for k, v in raw.items():
            merged.setdefault(k, v or "")
        _cache["values"], _cache["mtime"] = merged, mtime
    return _cache["values"]


def get(key: str, default: str = "") -> str:
    v = load().get(key)
    return default if v in (None, "") else str(v)


def flag(key: str, default: bool = True) -> bool:
    v = get(key, "On" if default else "Off").strip().lower()
    return v in ("on", "true", "1", "yes")


def save(updates: dict) -> None:
    """Write values into .env (creating it if needed). Existing keys are kept."""
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")
    for k, v in updates.items():
        set_key(str(ENV_PATH), k, "" if v is None else str(v), quote_mode="never")
    _cache["mtime"] = None  # force reload


def username() -> str:
    return get("Username", "Sir")


def assistant_name() -> str:
    return get("Assistantname", "Jarvis")


def wake_words() -> list:
    words = [w.strip().lower() for w in get("WakeWords", "jarvis,null").split(",") if w.strip()]
    n = assistant_name().strip().lower()
    if n and n not in words:
        words.append(n)
    return words
