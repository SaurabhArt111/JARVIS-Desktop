# -*- coding: utf-8 -*-
"""Local, instant skills (work offline, no AI key needed).

`run_local(text, ctx)` returns a Result, or None when the text isn't a local command
and should go to the AI. Compound commands ("open chrome and set a timer for 5
minutes") are split and executed in order.
"""
import ast
import datetime as dt
import operator
import random
import re
import sys
import time
from pathlib import Path

import requests

from Backend import Automation, Config, Scheduler, SystemControl as SC, WindowControl as WC
from Backend.Config import NOTES_DIR, log
from Backend.Result import Result

IS_WIN = sys.platform == "win32"

JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "I would tell you a UDP joke, but you might not get it.",
    "There are only 10 kinds of people: those who understand binary and those who don't.",
    "A SQL query walks into a bar, walks up to two tables and asks: can I join you?",
    "Why did the developer go broke? Because he used up all his cache.",
    "I told my computer I needed a break, and it said: no problem, I'll go to sleep.",
]

ORD = {"first": 1, "1st": 1, "one": 1, "main": 1, "primary": 1, "second": 2, "2nd": 2, "two": 2, "third": 3, "3rd": 3,
       "three": 3, "fourth": 4, "4th": 4, "four": 4}

VERBS = ("open", "launch", "start", "close", "switch", "go to", "focus", "minimi", "maximi", "restore", "move", "snap", "send",
         "set", "start", "stop", "volume", "mute", "unmute", "turn", "increase", "decrease", "lower", "raise", "brightness",
         "take", "show", "list", "lock", "type", "press", "scroll", "play", "pause", "next", "previous", "remind", "what", "tell",
         "search", "google", "youtube", "read", "calculate", "put", "bring", "hide", "pull", "jump", "make", "put")


# ------------------------------------------------------------------ helpers
def _strip(text):
    t = text.strip().lower()
    for w in Config.wake_words() + ["hey", "ok", "okay", "yo"]:
        t = re.sub(rf"^(?:hey\s+|ok\s+|okay\s+)?{re.escape(w)}[\s,:.!-]*", "", t)
    t = re.sub(r"^(?:please|can you|could you|would you|will you|i want you to|i need you to)\s+", "", t)
    t = re.sub(r"\s+(?:please|for me|now)[.!?]*$", "", t)
    return t.strip(" .!?,")


def _ordinal_display(s):
    s = s.strip().lower()
    m = re.search(r"\b(\d)\b", s)
    if m:
        return int(m.group(1))
    for k, v in ORD.items():
        if re.search(rf"\b{k}\b", s):
            return v
    return None


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos,
        ast.FloorDiv: operator.floordiv}


def _safe_eval(expr):
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            l, r = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and abs(r) > 64:
                raise ValueError("exponent too large")
            return _OPS[type(n.op)](l, r)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("unsupported")
    return ev(ast.parse(expr, mode="eval").body)


def _calc(t):
    m = re.match(r"^(?:calculate|compute|what(?:'s| is)|how much is|solve|whats)\s+(.+)$", t)
    if not m:
        return None
    e = m.group(1)
    pm = re.match(r"^(\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+(\d+(?:\.\d+)?)$", e)
    if pm:
        v = float(pm.group(1)) * float(pm.group(2)) / 100
        return Result(f"{pm.group(1)} percent of {pm.group(2)} is {v:g}.", icon="hash")
    for a, b in ((r"\bplus\b", "+"), (r"\bminus\b", "-"), (r"\bmultiplied by\b|\btimes\b|\bx\b", "*"),
                 (r"\bdivided by\b|\bover\b", "/"), (r"\bto the power of\b|\bpower\b", "**"), (r"\bmod(?:ulo)?\b", "%")):
        e = re.sub(a, b, e)
    e = e.replace("^", "**").replace(",", "")
    if not re.fullmatch(r"[\d\s+\-*/().%]+", e) or not re.search(r"\d", e) or not re.search(r"[+\-*/%]", e):
        return None
    try:
        v = _safe_eval(e.strip())
        return Result(f"That's {v:,.10g}.", icon="hash", card={"type": "info", "title": f"{v:,.10g}", "subtitle": e.strip(), "icon": "hash"})
    except ZeroDivisionError:
        return Result.error("I can't divide by zero.")
    except Exception:
        return None


# ------------------------------------------------------------------ weather
def weather(city=""):
    city = city or Config.get("WeatherCity")
    try:
        r = requests.get(f"https://wttr.in/{requests.utils.quote(city)}?format=j1", timeout=8,
                         headers={"User-Agent": "curl/8"})
        r.raise_for_status()
        j = r.json()
        cur = j["current_condition"][0]
        area = j["nearest_area"][0]["areaName"][0]["value"]
        desc = cur["weatherDesc"][0]["value"]
        temp, feels = cur["temp_C"], cur["FeelsLikeC"]
        card = {"type": "weather", "city": area, "temp": temp, "desc": desc, "feels": feels,
                "humidity": cur["humidity"], "wind": cur["windspeedKmph"]}
        return Result(f"It's {temp} degrees and {desc.lower()} in {area}, feels like {feels}. Humidity {cur['humidity']} percent.",
                      icon="cloud", card=card)
    except Exception as e:
        log.info("weather failed: %s", e)
        return Result.error("I couldn't fetch the weather. Check your internet connection.", icon="cloud-off")


# ----------------------------------------------------------------- windows
def _target_window(name):
    if not IS_WIN:
        return None, Result.error(WC.UNSUPPORTED)
    name = (name or "").strip()
    if name in ("", "this", "it", "this window", "current", "current window", "active window", "that", "that window"):
        w = WC.active_window()
        return (w, None) if w else (None, Result.error("I can't tell which window is active."))
    w = WC.find_window(name)
    if not w:
        return None, Result.error(f"I couldn't find an open window matching '{name}'.", icon="search")
    return w, None


def _win_card(w, verb, extra=None):
    c = {"type": "window", "title": w.title, "process": w.process, "display": w.monitor, "verb": verb}
    c.update(extra or {})
    return c


def _windows_list():
    if not IS_WIN:
        return Result.error(WC.UNSUPPORTED)
    ws = WC.list_windows()
    if not ws:
        return Result("I don't see any open windows.", icon="layout")
    items = [{"title": w.title, "process": w.process.replace(".exe", ""), "display": w.monitor, "min": w.minimized} for w in ws[:12]]
    names = ", ".join(sorted({i["process"].title() for i in items})[:8])
    return Result(f"You have {len(ws)} windows open: {names}.", icon="layout", card={"type": "windows", "items": items})


def _displays_list():
    if not IS_WIN:
        return Result.error(WC.UNSUPPORTED)
    ms = WC.list_monitors()
    items = [{"index": m.index, "w": m.w, "h": m.h, "primary": m.primary} for m in ms]
    n = len(ms)
    return Result(f"You have {n} display{'s' if n != 1 else ''} connected.", icon="monitor", card={"type": "displays", "items": items})


# --------------------------------------------------------------- notes
def _add_note(text):
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    path = NOTES_DIR / "notes.txt"
    with open(path, "a", encoding="utf-8") as f:   # append only
        f.write(f"[{dt.datetime.now():%Y-%m-%d %H:%M}] {text}\n")
    return Result(f"Noted: {text}", icon="file-text", card={"type": "info", "title": "Note saved", "subtitle": text, "icon": "file-text"})


def _read_notes():
    path = NOTES_DIR / "notes.txt"
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return Result("You don't have any notes yet.", icon="file-text")
    lines = path.read_text(encoding="utf-8").strip().splitlines()[-5:]
    return Result("Your latest notes: " + " ... ".join(l.split("] ", 1)[-1] for l in lines), icon="file-text")


# ----------------------------------------------------------- one command
def _one(t, ctx):
    """Try to execute a single normalised command. Returns Result or None."""
    # ---- time / date
    if re.fullmatch(r"(?:what(?:'s| is) the |what time is it|tell me the |whats the )?(?:current )?time(?: is it)?(?: now| right now)?", t) or t in ("what time is it", "time please"):
        n = dt.datetime.now()
        return Result(f"It's {n.strftime('%I:%M %p').lstrip('0')}.", icon="clock", card={"type": "info", "title": n.strftime("%I:%M %p").lstrip("0"), "subtitle": n.strftime("%A, %d %B"), "icon": "clock"})
    if re.search(r"\b(what(?:'s| is) (?:the )?(?:today'?s )?date|what day is (?:it|today)|today'?s date)\b", t):
        n = dt.datetime.now()
        return Result(f"Today is {n.strftime('%A, %d %B %Y')}.", icon="calendar", card={"type": "info", "title": n.strftime("%A"), "subtitle": n.strftime("%d %B %Y"), "icon": "calendar"})

    # ---- help / identity / jokes
    if re.search(r"\b(what can you do|help me|show (?:me )?(?:your )?(?:commands|features|capabilities)|your capabilities)\b", t):
        return Result("I can open and control apps and windows across all your displays, adjust volume and brightness, "
                      "set timers and reminders, take notes, check the weather, search the web, write content and "
                      "answer anything you ask. I never delete anything.", icon="zap", kind="info")
    if re.search(r"\btell me a joke\b|\bmake me laugh\b|^joke$", t):
        return Result(random.choice(JOKES), icon="smile", kind="chat")

    # ---- calculator
    r = _calc(t)
    if r:
        return r

    # ---- weather
    m = re.match(r"^(?:what(?:'s| is) the |how(?:'s| is) the |show (?:me )?the |tell me the |check the |get the )?weather(?: like)?(?: (?:in|at|for) (.+?))?(?: today| now| right now)?$", t)
    if m or re.match(r"^(?:is it|will it) (?:going to )?(?:rain|raining|hot|cold|sunny)", t):
        return weather((m.group(1) if m and m.group(1) else "").strip())

    # ---- timers
    m = re.match(r"^(?:set|start|create)\s+(?:a\s+|an\s+)?(?:timer|countdown)(?:\s+for)?\s+(.+)$", t) or re.match(r"^timer\s+(?:for\s+)?(.+)$", t)
    if m:
        secs = Scheduler.parse_duration(m.group(1))
        if not secs:
            return Result.error("For how long? Say something like five minutes.")
        tm = ctx.scheduler.add_timer(secs, "Timer")
        h, rem = divmod(secs, 3600)
        mi, s = divmod(rem, 60)
        pl = lambda n, w: f"{n} {w}" + ("" if n == 1 else "s")
        nice = " ".join(p for p in (pl(h, "hour") if h else "", pl(mi, "minute") if mi else "", pl(s, "second") if s else "") if p)
        return Result(f"Timer set for {nice}.", icon="clock", card={"type": "timer", "seconds": secs, "ends": tm["ends"], "label": "Timer"})
    if re.match(r"^(?:stop|cancel|end)\s+(?:the\s+|my\s+|all\s+)?timers?$", t):
        n = ctx.scheduler.stop_timers()
        return Result("Timer stopped." if n else "There's no timer running.", icon="clock")
    if re.match(r"^(?:how much time (?:is )?left|check (?:the )?timer|timer status)", t):
        ts = ctx.scheduler.active_timers()
        if not ts:
            return Result("No timers are running.", icon="clock")
        left = int(ts[0]["ends"] - time.time())
        return Result(f"{left // 60} minutes and {left % 60} seconds left.", icon="clock",
                      card={"type": "timer", "seconds": ts[0]["seconds"], "ends": ts[0]["ends"], "label": ts[0]["label"]})

    # ---- reminders
    m = re.match(r"^(?:remind me|set (?:a )?reminder|reminder)\s*(?:to|that|for|about)?\s*(.+)$", t)
    if m:
        body = m.group(1)
        when, text = Scheduler.parse_when(body)
        if not when:
            return Result.error("When should I remind you? Try: remind me in 10 minutes to stretch.")
        text = re.sub(r"^(?:to|that|about)\s+", "", text).strip() or "your reminder"
        ctx.scheduler.add_reminder(when, text)
        nice = when.strftime("%I:%M %p on %A %d %B").lstrip("0")
        return Result(f"Okay, I'll remind you to {text} at {nice}.", icon="bell",
                      card={"type": "info", "title": "Reminder set", "subtitle": f"{text} - {nice}", "icon": "bell"})
    if re.search(r"\b(?:my|upcoming) reminders\b|\bwhat(?:'s| are) my reminders\b", t):
        up = ctx.scheduler.upcoming()[:4]
        if not up:
            return Result("You have no upcoming reminders.", icon="bell")
        return Result("Upcoming: " + "; ".join(f"{r['text']} at {r['when'].replace('T', ' ')}" for r in up), icon="bell")

    # ---- notes
    m = re.match(r"^(?:take a note|make a note|note down|note that|write down|add a note)\s*(?:that|to|:)?\s*(.+)$", t)
    if m:
        return _add_note(m.group(1))
    if re.match(r"^(?:read|show) (?:me )?my notes$", t):
        return _read_notes()

    # ---- volume / brightness / media
    if re.match(r"^(?:mute|unmute)(?: (?:the )?(?:volume|sound|audio))?$|^(?:volume|sound) (?:mute|unmute)$|^turn (?:off|on) (?:the )?(?:sound|volume)$", t):
        ok, msg = SC.toggle_mute()
        return Result(msg, ok=ok, icon="volume-x", card={"type": "level", "label": "Muted", "value": 0, "icon": "volume-x"} if ok else None)
    m = re.match(r"^(?:set )?(?:the )?(volume|brightness)(?: to| at)?\s+(\d{1,3})\s*(?:%|percent)?$", t) or re.match(r"^(?:set|change|turn)\s+(?:the\s+)?(volume|brightness)\s+(?:to|at)\s+(\d{1,3})", t)
    if m:
        what, v = m.group(1), int(m.group(2))
        ok, msg = (SC.set_volume(v) if what == "volume" else SC.set_brightness(v))
        return Result(msg, ok=ok, icon="volume-2" if what == "volume" else "sun",
                      card={"type": "level", "label": what.title(), "value": min(v, 100), "icon": "volume-2" if what == "volume" else "sun"} if ok else None)
    m = re.match(r"^(?:turn |make it |bring )?(?:the )?(volume|sound|brightness)\s+(up|down)$|^(increase|decrease|raise|lower|reduce)\s+(?:the )?(volume|sound|brightness)$|^(louder|quieter|brighter|dimmer)$", t)
    if m:
        g = [x for x in m.groups() if x]
        up = any(x in ("up", "increase", "raise", "louder", "brighter") for x in g)
        is_b = any(x in ("brightness", "brighter", "dimmer") for x in g)
        fn = SC.change_brightness if is_b else SC.change_volume
        ok, msg = fn(10 if up else -10)
        val = SC.get_brightness() if is_b else SC.get_volume()
        icon = "sun" if is_b else ("volume-2" if up else "volume-1")
        return Result(msg, ok=ok, icon=icon, card={"type": "level", "label": "Brightness" if is_b else "Volume", "value": val if val is not None else 50, "icon": icon} if ok else None)
    if re.match(r"^(?:play|pause|resume)(?: the)?(?: music| media| song| video)?$|^play pause$|^(?:pause|resume) (?:music|media|song|video)$", t):
        ok, msg = SC.media("playpause")
        return Result(msg, ok=ok, icon="play-circle", card={"type": "info", "title": "Play / Pause", "icon": "play-circle"} if ok else None)
    if re.match(r"^(?:next|skip)(?: (?:track|song|video))?$|^skip (?:this )?(?:track|song)$", t):
        ok, msg = SC.media("next")
        return Result(msg, ok=ok, icon="skip-forward", card={"type": "info", "title": "Next track", "icon": "skip-forward"} if ok else None)
    if re.match(r"^(?:previous|go back|last)(?: (?:track|song))?$|^previous (?:track|song)$", t):
        ok, msg = SC.media("prev")
        return Result(msg, ok=ok, icon="skip-back", card={"type": "info", "title": "Previous track", "icon": "skip-back"} if ok else None)

    # ---- system
    if re.match(r"^(?:take|capture|grab)\s+(?:a\s+)?screen\s?shot|^screenshot$", t):
        ok, msg = SC.screenshot()
        return Result("Screenshot saved to your Pictures folder." if ok else msg, ok=ok, icon="camera",
                      card={"type": "info", "title": "Screenshot saved", "subtitle": "Pictures / Screenshots", "icon": "camera"} if ok else None)
    if re.match(r"^lock(?: (?:the |my )?(?:screen|pc|computer|laptop))?$", t):
        ok, msg = SC.lock()
        return Result(msg, ok=ok, icon="lock")
    if re.match(r"^(?:go to sleep|sleep(?: (?:the |my )?(?:pc|computer|laptop))?|put (?:the |my )?(?:pc|computer|laptop) to sleep)$", t):
        ok, msg = SC.sleep_pc()
        return Result(msg, ok=ok, icon="moon")
    if re.search(r"\b(battery|system status|system info|how(?:'s| is) my (?:pc|computer|system)|cpu usage|ram usage|memory usage)\b", t):
        s = SC.stats()
        b = s["battery"]
        extra = f" Battery {b['percent']} percent{' and charging' if b['plugged'] else ''}." if b else ""
        return Result(f"CPU is at {s['cpu']:.0f} percent, memory {s['ram']:.0f} percent, disk {s['disk']:.0f} percent.{extra}",
                      icon="cpu", card={"type": "stats", **{k: v for k, v in s.items()}})
    m = re.match(r"^(?:open|show|go to) (wi-?fi|bluetooth|display|sound|network|battery|apps|windows update|privacy|notifications) settings$", t)
    if m:
        page = {"wifi": "network-wifi", "wi-fi": "network-wifi", "bluetooth": "bluetooth", "display": "display", "sound": "sound",
                "network": "network", "battery": "batterysaver", "apps": "appsfeatures", "windows update": "windowsupdate",
                "privacy": "privacy", "notifications": "notifications"}[m.group(1)]
        ok, msg = SC.open_settings(page)
        return Result(msg, ok=ok, icon="settings")

    # ---- keyboard helpers
    m = re.match(r"^type\s+(.+)$", t)
    if m:
        raw = m.group(1)
        ok, msg = SC.type_text(raw)
        return Result(msg, ok=ok, icon="type")
    m = re.match(r"^press\s+(.+)$", t)
    if m:
        ok, msg = SC.press_key(m.group(1))
        return Result(msg, ok=ok, icon="command")
    m = re.match(r"^scroll\s+(up|down)$", t)
    if m:
        ok, msg = SC.scroll(m.group(1))
        return Result(msg, ok=ok, icon="chevrons-" + m.group(1))
    keys = {"new tab": ("ctrl", "t"), "refresh": ("f5",), "refresh page": ("f5",), "reload": ("f5",), "go back": ("alt", "left"),
            "next tab": ("ctrl", "tab"), "previous tab": ("ctrl", "shift", "tab"), "undo": ("ctrl", "z"), "redo": ("ctrl", "y"),
            "copy": ("ctrl", "c"), "paste": ("ctrl", "v"), "cut": ("ctrl", "x"), "select all": ("ctrl", "a"), "save": ("ctrl", "s"),
            "find": ("ctrl", "f"), "zoom in": ("ctrl", "+"), "zoom out": ("ctrl", "-")}
    if t in keys:
        ok, msg = SC.hotkey(*keys[t])
        return Result(f"Done: {t}.", ok=ok, icon="command")

    # ---- windows & displays
    if re.match(r"^(?:list|show|what)(?: me)?(?: all)?(?: the| my)? (?:open )?(?:windows|apps|applications)(?: are open| do i have open)?$|^what(?:'s| is) open$|^what(?:'s| is) running$|^what apps are open$", t):
        return _windows_list()
    if re.match(r"^(?:list|show|how many|what)(?: me)?(?: all)?(?: the| my| of my)? (?:displays|monitors|screens)(?: do i have| are connected| are there)?$|^how many (?:displays|monitors|screens)", t):
        return _displays_list()
    if re.match(r"^(?:show|go to|minimi[sz]e all(?: windows)?(?: and show)?) (?:the )?desktop$", t):
        return Result("Showing the desktop.", icon="monitor") if (IS_WIN and WC.show_desktop()) else Result.error(WC.UNSUPPORTED)
    if re.match(r"^(?:next|switch)(?: to the previous)?(?: window| app)$|^alt tab$|^switch (?:window|app)s?$", t):
        return Result("Switching window.", icon="repeat") if (IS_WIN and WC.alt_tab()) else Result.error(WC.UNSUPPORTED)
    m = re.match(r"^(?:go to |switch to |move to )?(next|previous|left|right) (?:virtual )?desktop$", t)
    if m:
        d = "right" if m.group(1) in ("next", "right") else "left"
        return Result(f"Switched to the {m.group(1)} desktop.", icon="columns") if (IS_WIN and WC.virtual_desktop(d)) else Result.error(WC.UNSUPPORTED)

    m = re.match(r"^(?:move|send|throw|push|put|drag|bring)\s+(.+?)\s+(?:over\s+)?(?:to|on|onto)\s+(?:the\s+)?(.*?)\s*(?:display|screen|monitor)(?:\s*(\w+))?$", t) \
        or re.match(r"^(?:move|send|put)\s+(.+?)\s+(?:to|on)\s+(?:the\s+)?(?:(next|other|another|second|first|third|main|primary|left|right)\s+)(?:display|screen|monitor)$", t)
    if m:
        name = m.group(1)
        which = " ".join(x for x in m.groups()[1:] if x)
        w, err = _target_window(re.sub(r"\b(window|the)\b", "", name).strip())
        if err:
            return err
        mons = WC.list_monitors()
        if len(mons) < 2:
            return Result.error("I only see one display connected.", icon="monitor")
        idx = _ordinal_display(which)
        if idx is None:
            if re.search(r"next|other|another", which):
                idx = (w.monitor % len(mons)) + 1
            elif "left" in which:
                idx = 1
            elif "right" in which:
                idx = len(mons)
        if idx is None:
            return Result.error("Which display? Say display 1, 2, or next.")
        ok, msg = WC.move_to_monitor(w.hwnd, idx)
        return Result(f"Moved {w.process.replace('.exe', '').title()} to {msg}." if ok else msg, ok=ok, icon="monitor",
                      card=_win_card(w, "Moved", {"display": idx}) if ok else None)

    m = re.match(r"^(?:snap|put|dock|tile|arrange)\s+(.+?)\s+(?:to |on |at )?(?:the )?(top[- ]left|top[- ]right|bottom[- ]left|bottom[- ]right|left|right|top|bottom|center|centre|full(?: screen)?)(?: half| side| corner)?$", t)
    if m:
        w, err = _target_window(m.group(1))
        if err:
            return err
        where = m.group(2).replace(" ", "-").replace("centre", "center").replace("full-screen", "full")
        ok, msg = WC.snap(w.hwnd, where)
        return Result(f"Snapped {w.process.replace('.exe', '').title()} to the {msg}." if ok else msg, ok=ok, icon="columns",
                      card=_win_card(w, "Snapped") if ok else None)

    m = re.match(r"^(minimi[sz]e|maximi[sz]e|restore|hide|full ?screen)\s+(?:the\s+)?(.*)$", t)
    if m:
        verb, name = m.group(1), m.group(2)
        if verb.startswith("minimi") and re.fullmatch(r"all(?: windows)?|everything", name):
            return Result("Showing the desktop.", icon="monitor") if (IS_WIN and WC.show_desktop()) else Result.error(WC.UNSUPPORTED)
        w, err = _target_window(name)
        if err:
            return err
        fn, past, icon = {"mi": (WC.minimize, "Minimized", "minimize-2"), "ma": (WC.maximize, "Maximized", "maximize-2"),
                          "re": (WC.restore, "Restored", "refresh-cw"), "hi": (WC.minimize, "Minimized", "minimize-2"),
                          "fu": (WC.maximize, "Maximized", "maximize-2")}[verb[:2]]
        fn(w.hwnd)
        return Result(f"{past} {w.process.replace('.exe', '').title()}.", icon=icon, card=_win_card(w, past))

    m = re.match(r"^(?:switch to|switch over to|go to|jump to|focus(?: on)?|bring up|bring|activate|show me|pull up|take me to)\s+(?:the\s+)?(.+?)(?:\s+window)?$", t)
    if m and not re.search(r"desktop|settings$", m.group(1)):
        w, err = _target_window(m.group(1))
        if w:
            WC.focus(w.hwnd)
            return Result(f"Switched to {w.process.replace('.exe', '').title()} on display {w.monitor}.", icon="external-link", card=_win_card(w, "Switched to"))
        if re.match(r"^(?:switch|go|jump|take)", t) and m.group(1) not in ("it", "this", "that", "sleep", "bed"):
            return Automation.open_app(m.group(1))   # not running yet -> launch it
        return None
    m = re.match(r"^close\s+(?:the\s+)?(.+?)(?:\s+window)?$", t)
    if m and not re.search(r"\b(tab|file|folder)\b", m.group(1)):
        w, err = _target_window(m.group(1))
        if err:
            return err
        WC.close_window(w.hwnd)
        return Result(f"Asked {w.process.replace('.exe', '').title()} to close. It will ask first if you have unsaved work.", icon="x-circle", card=_win_card(w, "Closing"))
    if t in ("close tab", "close this tab"):
        ok, msg = SC.hotkey("ctrl", "w")
        return Result("Tab closed.", ok=ok, icon="x")

    # ---- open / play / search
    m = re.match(r"^(?:open|launch|start|run)\s+(.+)$", t)
    if m:
        return Automation.open_app(m.group(1))
    m = re.match(r"^(?:play)\s+(.+)$", t)
    if m:
        return Automation.play(m.group(1))
    m = re.match(r"^(?:search|google|look up|look for|find)\s+(?:for\s+)?(.+?)(?:\s+(?:on|in) google)?$", t)
    if m and not re.search(r"\b(?:on|in) youtube$", t) and not re.match(r"^find (?:my|the) ", t):
        return Automation.google_search(m.group(1))
    m = re.match(r"^(?:search|find|look up)\s+(.+?)\s+(?:on|in) youtube$|^youtube(?: search)?\s+(.+)$", t)
    if m:
        return Automation.youtube_search(m.group(1) or m.group(2))
    return None


_SPLIT = re.compile(r"\s*(?:,\s*and then|\band then\b|\bthen\b|\band\b|,)\s+", re.I)


def run_local(text, ctx):
    """Return Result for a local command (possibly compound) or None to defer to the AI."""
    t = _strip(text)
    if not t:
        return None
    parts = [p.strip() for p in _SPLIT.split(t) if p.strip()]
    if len(parts) >= 2 and all(p.startswith(VERBS) for p in parts):
        results = []
        for p in parts:
            r = _one(p, ctx)
            if r is None:
                results = None
                break
            results.append(r)
        if results:
            ok = all(r.ok for r in results)
            return Result(" ".join(r.text for r in results), ok=ok, icon=results[-1].icon, card=results[-1].card)
    return _one(t, ctx)
