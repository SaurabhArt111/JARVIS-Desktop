# -*- coding: utf-8 -*-
"""Actions that touch the outside world: apps, web, content, images, messaging.

No function here deletes anything. Generated files never overwrite existing ones.
"""
import datetime
import os
import re
import subprocess
import sys
import threading
import urllib.parse
import webbrowser

from Backend import Apps, Browsers, Config, LLM, WindowControl as WC
from Backend.Config import CONTENT_DIR, log
from Backend.Result import Result

IS_WIN = sys.platform == "win32"

SITES = {
    "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com",
    "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com", "twitter": "https://x.com",
    "x": "https://x.com", "linkedin": "https://www.linkedin.com", "github": "https://github.com",
    "reddit": "https://www.reddit.com", "netflix": "https://www.netflix.com", "amazon": "https://www.amazon.in",
    "maps": "https://maps.google.com", "google maps": "https://maps.google.com", "chatgpt": "https://chatgpt.com",
    "whatsapp web": "https://web.whatsapp.com", "drive": "https://drive.google.com", "google drive": "https://drive.google.com",
    "stackoverflow": "https://stackoverflow.com", "wikipedia": "https://www.wikipedia.org",
}


def _clean_app(name: str) -> str:
    name = re.sub(r"\b(the|app|application|program|please|for me)\b", " ", name.lower())
    return " ".join(name.split()).strip(" .,!?")


# -------------------------------------------------------------------- browser tasks
def browse(title, url, text, icon="globe", subtitle="", links=None) -> Result:
    """Browser-related task. Depending on BrowserMode the link opens right away ('direct') or is shown in the
    Dynamic Island / chat with a countdown and a browser picker ('countdown' | 'ask')."""
    mode = Config.get("BrowserMode", "countdown").lower()
    if mode == "direct":
        ok, msg = Browsers.open_url(url, Config.get("PreferredBrowser") or None)
        return Result(text, ok=ok, icon=icon, card={"type": "info", "title": title, "subtitle": msg, "icon": icon})
    return Result(text, icon=icon, card={"type": "browse", "title": title, "url": url, "subtitle": subtitle, "icon": icon,
                                         "links": links or [], "auto_secs": 3 if mode == "countdown" else 0})


_SYSTEM_APPS = {
    "explorer": "explorer.exe", "file explorer": "explorer.exe", "files": "explorer.exe", "notepad": "notepad.exe",
    "calculator": "calc.exe", "calc": "calc.exe", "paint": "mspaint.exe", "cmd": "cmd.exe", "command prompt": "cmd.exe",
    "powershell": "powershell.exe", "task manager": "taskmgr.exe", "control panel": "control.exe", "settings": "ms-settings:",
    "windows settings": "ms-settings:", "snipping tool": "snippingtool.exe", "terminal": "wt.exe", "registry editor": "regedit.exe",
    "camera": "microsoft.windows.camera:", "clock": "ms-clock:", "store": "ms-windows-store:", "this pc": "explorer.exe",
}


def open_app(name: str) -> Result:
    app = _clean_app(name)
    if not app:
        return Result.error("Which app should I open?")
    # 1) already running? bring it to the front (works across displays)
    if IS_WIN:
        w = WC.find_window(app)
        if w:
            WC.focus(w.hwnd)
            return Result(f"{w.process.replace('.exe', '').title() or app.title()} is already open. "
                          f"I brought it forward on display {w.monitor}.", icon="external-link",
                          card={"type": "window", "title": w.title, "display": w.monitor, "verb": "Switched to"})
    # 2) known website / URL -> browser card (choose the browser right in the island)
    if app in SITES:
        return browse(app.title(), SITES[app], f"Opening {app.title()}.", "globe")
    if re.match(r"^[\w-]+(\.[\w-]+)*\.(com|in|org|net|io|dev|ai|co|app|edu|gov)(/\S*)?$", app):
        return browse(app, "https://" + app, f"Opening {app}.", "globe")
    # 3) Windows built-ins launch instantly (AppOpener can take several seconds)
    if IS_WIN and app in _SYSTEM_APPS:
        try:
            os.startfile(_SYSTEM_APPS[app])
            return Result(f"Opening {app.title()}.", icon="external-link", card={"type": "info", "title": f"Opening {app.title()}", "icon": "external-link"})
        except Exception as e:
            log.info("startfile %s failed: %s", app, e)
    # 4) installed application - resolved against the real Start Menu / Store / registered apps index
    entry, score = Apps.resolve(app)
    if entry:
        ok, msg = Apps.launch(entry)
        if not ok:
            return Result.error(msg, icon="alert-triangle")
        w = WC.wait_for_window(entry["name"], 3.0) if IS_WIN else None
        if w:
            return Result(f"Opening {entry['name']}.", icon="external-link",
                          card={"type": "window", "title": w.title, "display": w.monitor, "verb": "Opened", "exe": w.exe})
        return Result(f"I started {entry['name']}. It may take a moment to appear.", icon="external-link",
                      card={"type": "info", "title": f"Starting {entry['name']}", "subtitle": "Waiting for its window…", "icon": "loader"})
    # 5) not installed: say so honestly and offer a web search (never claim success)
    hint = Apps.suggest(app)
    msg = f"I couldn't find an app called {app} on this PC."
    if hint:
        msg += " Did you mean " + " or ".join(hint[:2]) + "?"
    r = browse(f"Search the web for {app}", "https://www.google.com/search?q=" + urllib.parse.quote(app), msg + " I can search the web for it.", "search")
    r.ok = False
    r.card["auto_secs"] = 0          # never auto-open a search for a failed app launch
    return r


def close_app(name: str) -> Result:
    """Politely ask an app's window to close (WM_CLOSE). Unsaved work is protected by the app itself."""
    if not IS_WIN:
        return Result.error(WC.UNSUPPORTED)
    w = WC.find_window(_clean_app(name))
    if not w:
        return Result.error(f"I couldn't find an open window for {name}.")
    WC.close_window(w.hwnd)
    return Result(f"Asked {w.process.replace('.exe', '').title()} to close. If it has unsaved work it will ask you first.",
                  icon="x-circle", card={"type": "window", "title": w.title, "display": w.monitor, "verb": "Closing"})


# ---------------------------------------------------------------------- web
def google_search(topic: str) -> Result:
    return browse(f"Google: {topic}", "https://www.google.com/search?q=" + urllib.parse.quote(topic),
                  f"Searching Google for {topic}.", "search", "Google search")


def youtube_search(topic: str) -> Result:
    return browse(f"YouTube: {topic}", "https://www.youtube.com/results?search_query=" + urllib.parse.quote(topic),
                  f"Searching YouTube for {topic}.", "youtube", "YouTube search")


def play(query: str) -> Result:
    query = re.sub(r"\b(on youtube|on spotify)\b", "", query).strip()
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    try:
        import pywhatkit
        direct = pywhatkit.playonyt(query, open_video=False)       # resolves the first matching video, no browser yet
        if isinstance(direct, str) and direct.startswith("http"):
            url = direct
    except Exception as e:
        log.info("could not resolve a video for %r: %s", query, e)
    return browse(f"Play: {query}", url, f"Playing {query}.", "play-circle", "YouTube")


# ------------------------------------------------------------------ content
def _unique_path(base: str):
    p = CONTENT_DIR / f"{base}.txt"
    if p.exists():  # never overwrite
        p = CONTENT_DIR / f"{base}_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt"
    return p


def write_content(topic: str) -> Result:
    topic = re.sub(r"^content\s+", "", topic).strip()
    text = LLM.chat([{"role": "system", "content": "You are a professional content writer. Write exactly what is asked, "
                      "well structured, without commentary."}, {"role": "user", "content": topic}],
                    temperature=0.7, max_tokens=1800, timeout=40)
    path = _unique_path(re.sub(r"[^\w\-]+", "_", topic.lower())[:60] or "content")
    path.write_text(text, encoding="utf-8")
    try:
        if IS_WIN:
            subprocess.Popen(["notepad.exe", str(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass
    return Result(f"I wrote it and opened it for you. It's saved as {path.name}.", icon="edit-3",
                  card={"type": "info", "title": "Content ready", "subtitle": path.name, "icon": "file-text"})


# ------------------------------------------------------------------- images
def generate_image(prompt: str) -> Result:
    key = Config.get("HuggingFaceAPIKey")
    if not key:
        return Result.error("Image generation needs a Hugging Face API key. Add it in Settings.", icon="image")
    prompt = re.sub(r"^generate image\s*(of)?\s*", "", prompt).strip()

    def work():
        try:
            from Backend.ImageGeneration import GenerateImages
            GenerateImages(prompt)
        except Exception as e:
            log.warning("image generation failed: %s", e)
    threading.Thread(target=work, daemon=True).start()
    return Result(f"Generating images of {prompt}. They'll open when ready.", icon="image",
                  card={"type": "info", "title": "Generating images", "subtitle": prompt, "icon": "image"})


# ---------------------------------------------------------------- messaging
def send_message(kind: str, rest: str) -> Result:
    m = re.match(r"\s*(?:to\s+)?(\S+?)\s*[: ]\s*(.+)", rest)
    if not m:
        return Result.error("Tell me who to message and what to say.")
    contact, message = m.group(1).strip(":"), m.group(2).strip()
    if not IS_WIN:
        return Result.error("Messaging automation works on Windows only.")
    try:
        if kind == "telegram":
            from Backend.TelegramMessage import send_telegram_message as fn
        else:
            from Backend.WhatsappMessage import send_whatsapp_message as fn
    except Exception as e:
        return Result.error(f"Messaging isn't available: {e}")
    threading.Thread(target=fn, args=(contact, message), daemon=True).start()
    return Result(f"Sending your {kind.title()} message to {contact}. Please don't touch the keyboard for a few seconds.",
                  icon="send", card={"type": "info", "title": f"{kind.title()} to {contact}", "subtitle": message, "icon": "send"})
