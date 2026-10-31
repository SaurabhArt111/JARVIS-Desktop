# -*- coding: utf-8 -*-
r"""Central configuration: paths, .env access, logging.

Program files (icons, graphics) are found relative to this project, so the app works no matter which folder it is launched from.
YOUR files - settings (.env), chats, notes, reminders, pictures, logs - live in a per-user data folder that survives updates, restarts and (above all)
packaging as an .exe, whose own folder is a temporary one that Windows clears:

    Windows        %LOCALAPPDATA%\Jarvis        (C:\Users\<you>\AppData\Local\Jarvis)
    other systems  the project folder (development), or ~/.local/share/Jarvis when frozen

The first start after an upgrade copies the old `.env` and `Data/` next to the program into the new folder (copy only - nothing is removed).
JARVIS_HOME / JARVIS_ENV / JARVIS_DATA override the places (portable installs, tests).
"""
import logging
import os
import re
import shutil
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import dotenv_values, set_key

from Backend.core import Secrets

ROOT = Path(__file__).resolve().parents[2]                 # Backend/core/Config.py -> the project folder
FROZEN = bool(getattr(sys, "frozen", False))


def app_home() -> Path:
    """The folder that holds the user's settings and data."""
    if os.environ.get("JARVIS_HOME"):
        return Path(os.environ["JARVIS_HOME"])
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Jarvis"
    if FROZEN:
        return Path.home() / ".local" / "share" / "Jarvis"
    return ROOT


APP_HOME = app_home()
ENV_PATH = Path(os.environ["JARVIS_ENV"]) if os.environ.get("JARVIS_ENV") else APP_HOME / ".env"
DATA_DIR = Path(os.environ["JARVIS_DATA"]) if os.environ.get("JARVIS_DATA") else APP_HOME / "Data"


def legacy_locations():
    """Where an older version kept its files: next to the program (and, for an .exe, next to the .exe itself)."""
    bases = [ROOT]
    if FROZEN:
        bases.append(Path(sys.executable).resolve().parent)
    return [b for b in bases if b.resolve() != APP_HOME.resolve()]


def migrate_legacy(env_path: Path = None, data_dir: Path = None, sources=None) -> list:
    """Copy the old .env and Data/ into the new folder once. Existing files in the new folder are never overwritten; nothing is deleted at the source.
    Returns what was copied (for the log)."""
    env_path, data_dir = env_path or ENV_PATH, data_dir or DATA_DIR
    done = []
    marker = data_dir / ".migrated"
    for base in (sources if sources is not None else legacy_locations()):
        try:
            old_env, old_data = base / ".env", base / "Data"
            if old_env.is_file() and not env_path.exists():
                env_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(old_env, env_path)
                done.append(str(old_env))
            if old_data.is_dir() and not marker.exists():
                for src in old_data.rglob("*"):
                    rel = src.relative_to(old_data)
                    if not src.is_file() or rel.parts[0] in ("Logs", "Sound") or src.name.endswith(".lock"):
                        continue                                           # logs / generated speech are not worth carrying over
                    dst = data_dir / rel
                    if not dst.exists():
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dst)
                done.append(str(old_data))
                data_dir.mkdir(parents=True, exist_ok=True)
                marker.write_text(f"copied from {old_data}\n", encoding="utf-8")
        except Exception:
            pass
    return done


if not os.environ.get("JARVIS_ENV") and not os.environ.get("JARVIS_DATA"):
    try:
        _moved = migrate_legacy()
    except Exception:
        _moved = []
else:
    _moved = []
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
    "OllamaModel": "",
    "OpenAIBaseURL": "https://api.openai.com/v1",
    "OpenAIModel": "gpt-4o-mini",
    "InputLanguage": "en",
    "AssistantVoice": "en-GB-RyanNeural",
    "SpeakReminders": "On",          # speak reminders and finished timers out loud
    "SpeakReplies": "Off",   # also speak replies to TYPED messages (voice requests are always spoken)
    "GreetAtLogin": "On",
    "IslandDeck": "On",             # the module deck in the Dynamic Island
    "IslandDeckHover": "On",        # hovering the idle island opens it
    "IslandModules": "music,today,focus,todo,shelf,clipboard,water,system",
    "IslandActivities": "On",       # live activities: charger, headphones, copied, screenshot, focus finished
    "IslandActCharging": "On",
    "IslandActDevices": "On",
    "IslandActCopied": "On",
    "IslandActScreenshots": "On",
    "IslandClipboardHistory": "On", # remember the last copied texts (memory only) for the Clipboard module
    "WaterGoalMl": "2000",           # also say the greeting when Jarvis starts with Windows (in the tray)
    "BargeIn": "On",                # interrupt Jarvis by talking while it speaks (works best with headphones)
    "FollowUp": "On",               # after a spoken answer, keep listening a few seconds so you can just carry on talking
    "SoundNotifications": "On",
    "IslandEnabled": "On",
    "IslandMini": "On",             # the small always-visible pill (click = type, double-click = open the app)
    "OrbStyle": "Glass",            # Glass | Reactor | Particles | Aura  (the Home centre visual)
    "IslandTheme": "Black",         # Black (always dark, like iPhone) | Match app (follows Light / Dark)
    "IslandDisplay": "cursor",     # cursor | primary | 1 | 2 | ...
    "ThemeMode": "System",          # System | Light | Dark
    "Accent": "Blue",
    "AIMode": "auto",               # auto | cloud | local
    # ---- Jarvis' own local AI (Backend/ai/LocalLLM.py): llama.cpp engine + GGUF models, no Ollama needed
    "LocalSetup": "",               # "" = the first-run offer has not been answered | done | skipped
    "WhisperModel": "base.en",      # tiny.en | base.en | small.en | base | small  (offline speech recognition)
    "LocalAI": "On",                # use the built-in local AI when it is installed
    "LocalFastModel": "",           # model id for commands / background tasks ("" = best installed small one)
    "LocalSmartModel": "",          # model id for conversation and reasoning ("" = best installed one that fits this PC)
    "LocalAutoSetup": "On",         # first start: download Jarvis' own AI (engine + Quick model) without asking
    "LocalGPU": "auto",             # auto | cpu | vulkan | cuda | off
    "LocalThreads": "auto",         # auto or a number of CPU threads
    "LocalKeepAliveMin": "10",      # minutes a model stays in memory after its last use (0 = never unload)
    "UseOllama": "On",
    "OllamaFastModel": "qwen2.5:0.5b",   # the Ollama model that reads commands when Jarvis' own engine is blocked by Windows
    "LocalTryOtherBuilds": "On",    # Windows blocked the engine: look for a recent build it accepts              # use Ollama too when it is already running on this PC (nothing to set up)
    "MicEnabled": "On",
    "MicDevice": "",
    "STTEngine": "google",          # google | whisper
    "BrowserMode": "countdown",     # countdown | ask | direct
    "PreferredBrowser": "",
    "HotkeyType": "ctrl+alt+k",
    "FontSize": "Medium",
    "WeatherCity": "",
    "StartMinimized": "Off",
    "EcoMode": "On",                # save power and RAM while Jarvis is in the background (EcoQoS, memory trim) - Backend/core/Eco.py
    "StartWithWindows": "On",       # start Jarvis (quietly, in the tray) when you log in to Windows - see Backend/core/Startup.py
    "GreetOnStart": "On",           # a time-of-day hello when Jarvis starts ("Good morning, sir")
    "SpeakGreeting": "On",          # ... spoken out loud (never when started hidden in the tray)
    "AppIcon": "Orb",               # Orb (follows the Home orb) | Glass | Reactor | Particles | Aura | Custom
    "AppIconFile": "",              # the picture used by the Custom icon (stored in Data/Icons)
    "AppIconShape": "Square",       # Round | Square (rounded corners)
    "AppIconFollowAccent": "On",    # tint the icon with the accent colour

    # ---- one brain: the chat AI decides, everything else is a tool it calls
    "AgentMaxSteps": "6",           # tool rounds per request (a safety limit)

    # ---- audio ducking: other sound goes quiet while Jarvis speaks
    "DuckEnabled": "On",
    "DuckLevel": "20",              # % of its normal volume that other apps keep while Jarvis talks
    "DuckFadeMs": "350",            # how long the fade down / back up takes
    "DuckWhileListening": "Off",    # also lower other sound while the microphone is capturing a command

    # ---- Dynamic Island
    "IslandShape": "Pill",          # Pill (floating) | Notch (attached to the top edge)
    "IslandIdle": "Auto",           # Auto (beat wave while music plays, dot otherwise) | Dot | Wave
    "IslandListenStyle": "Bar",     # Bar (island bar with orb + ribbon) | Orb (just your Home orb, no background)
    "IslandSize": "100",            # % of the standard idle size (70 - 140; hard maximum)
    "IslandOrbSize": "96",          # px of the orb in Orb mode (56 - 150; hard maximum)
    "IslandMusicHover": "On",       # hovering the idle island while music plays opens the player
    "IslandOverFullscreen": "On",   # keep the island above full-screen apps
    "IslandAccent": "",             # empty = follow the app accent, or a colour like #00A3E6
    "IslandChatCollapse": "4",      # seconds of inactivity before a small input bar (no conversation) folds back into the pill (0 = never)
    "IslandChatSession": "5",       # minutes: chat again within this time and the island reopens the whole scrolling conversation (it also stays open that long);
                                    # after a longer break the next tap gives a fresh small input bar (0 = always start with the small bar)
    "IslandSpeak": "Off",           # speak the answers to messages typed in the island chat (the speaker button there)
    "VoiceMuted": "Off",            # Jarvis's voice is muted everywhere (title-bar speaker / island speaker)
    "WakeSensitivity": "medium",    # low | medium | high - how readily the wake word fires
    "IslandStreamSync": "On",       # video on the island's display: the island becomes the StreamSync bar (Pill, Notch and Taskbar)
    "IslandTaskbarSync": "On",      # Taskbar shape: take the colour / transparency of the Windows taskbar so the island blends into it
    "IslandFullscreenBottom": "On", # Taskbar shape: while a video / game is full screen, sit at the very bottom of the display (the taskbar is hidden then)
    "IslandStreamFullscreenOnly": "Off",   # ... only when that video is full screen (a video in a normal window leaves the island alone)
    "IslandWidgetsOnAsk": "On",     # weather / system / reminders / music answers appear as island widgets

    # ---- images
    "ImageProvider": "auto",        # auto | huggingface | pollinations
    "ImageQuality": "best",         # best | fast
    "ImageModel": "",               # empty = automatic ladder (see Backend/integrations/ImageGeneration.py)
    "ImageCount": "1",              # 1 - 4 variations per request
    "ImageSize": "1024",            # square side in px
    "ImageAutoOpen": "Off",         # also open the finished picture in your image viewer (it always appears in the chat and island)
    "ImageAnimation": "On",         # the dot-matrix animation while an image is being made
    "PollinationsAPIKey": "",       # optional (free key from enter.pollinations.ai)
}

_logger = None


class _Redact(logging.Filter):
    """No key or token ever reaches the log file (an error text from a web service can contain the request URL, headers ...)."""

    def filter(self, record):
        try:
            msg = record.getMessage()
            red = Secrets.redact(msg, _secret_values())
            if red != msg:
                record.msg, record.args = red, ()
        except Exception:
            pass
        return True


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
            fh.addFilter(_Redact())
            log.addHandler(fh)
        except Exception:
            pass
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        sh.addFilter(_Redact())
        log.addHandler(sh)
    _logger = log
    return log


log = get_logger()

_cache = {"mtime": None, "values": {}, "checked": 0.0, "raw": set()}
_lock = threading.RLock()
RECHECK_S = 0.5                       # the settings file is looked at (a system call) at most twice a second - get() is called from paint code


def _secret_values():
    return [v for k, v in _cache["values"].items() if Secrets.is_secret_name(k) and isinstance(v, str) and len(v) >= 8]


def load() -> dict:
    """Return merged settings (defaults < .env). Re-read when the file changes. Secrets are opened here (they are sealed on disk)."""
    with _lock:
        now = time.monotonic()
        if _cache["values"] and now - _cache["checked"] < RECHECK_S:
            return _cache["values"]
        _cache["checked"] = now
        try:
            mtime = ENV_PATH.stat().st_mtime if ENV_PATH.exists() else None
        except OSError:
            mtime = None
        if mtime != _cache["mtime"] or not _cache["values"]:
            raw = dotenv_values(ENV_PATH) if ENV_PATH.exists() else {}
            raw = {k: (Secrets.unprotect(v) if Secrets.is_sealed(v) else v) for k, v in raw.items()}
            merged = dict(DEFAULTS)
            merged.update({k: v for k, v in raw.items() if v not in (None, "")})
            # keep keys that are intentionally blank (API keys etc.)
            for k, v in raw.items():
                merged.setdefault(k, v or "")
            _cache["values"], _cache["mtime"], _cache["raw"] = merged, mtime, set(raw)
            _cache["plain"] = {k: v for k, v in raw.items() if v}
        return _cache["values"]


def get(key: str, default: str = "") -> str:
    v = load().get(key)
    return default if v in (None, "") else str(v)


def flag(key: str, default: bool = True) -> bool:
    v = get(key, "On" if default else "Off").strip().lower()
    return v in ("on", "true", "1", "yes")


def save(updates: dict) -> None:
    """Write values into .env (creating it if needed). Existing keys are kept; values that did not change are not rewritten; secrets are sealed."""
    with _lock:
        cur = load()
        if not ENV_PATH.exists():
            ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
            ENV_PATH.write_text("", encoding="utf-8")
        for k, v in updates.items():
            val = "" if v is None else str(v)
            if k in _cache["raw"] and str(cur.get(k, "")) == val:
                continue
            set_key(str(ENV_PATH), k, Secrets.protect(val) if Secrets.is_secret_name(k) else val, quote_mode="never")
        _cache["mtime"] = None            # force a reload
        _cache["checked"] = 0.0


def seal_secrets() -> int:
    """Seal any plain-text secret that is still in the settings file (first start after an upgrade). Returns how many were sealed."""
    if not Secrets.IS_WIN or not ENV_PATH.exists():
        return 0
    n = 0
    try:
        with _lock:
            for k, v in dotenv_values(ENV_PATH).items():
                if v and Secrets.is_secret_name(k) and not Secrets.is_sealed(v):
                    sealed = Secrets.protect(v)
                    if sealed != v:
                        set_key(str(ENV_PATH), k, sealed, quote_mode="never")
                        n += 1
            _cache["mtime"] = None
            _cache["checked"] = 0.0
    except Exception:
        log.debug("could not seal secrets", exc_info=True)
    return n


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


if _moved:
    log.info("Copied your settings and data from %s into %s", ", ".join(_moved), APP_HOME)
if seal_secrets():
    log.info("API keys in the settings file are now sealed with your Windows account")
