# -*- coding: utf-8 -*-
"""Timers and reminders. Reminders persist to Data/reminders.json and are only
ever marked as done - never removed."""
import datetime as dt
import json
import os
import re
import threading
import time
import uuid

from Backend.Config import REMINDERS_PATH, log

_WORDNUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
            "forty five": 45, "fifty": 50, "sixty": 60, "half": 0.5}
_UNIT = {"s": 1, "sec": 1, "second": 1, "m": 60, "min": 60, "minute": 60, "h": 3600, "hr": 3600, "hour": 3600}


def parse_duration(text):
    """'5 minutes', '1 hour 30 minutes', 'half an hour', '90 seconds' -> seconds or None."""
    t = text.lower()
    total, found = 0.0, False
    if re.search(r"\bhalf an? hour\b", t):
        return 1800
    for m in re.finditer(r"(\d+(?:\.\d+)?|" + "|".join(sorted(_WORDNUM, key=len, reverse=True)) +
                         r")\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|s|m|h)\b", t):
        n = m.group(1)
        n = float(n) if n.replace(".", "").isdigit() else _WORDNUM.get(n, 0)
        u = m.group(2).rstrip("s") if len(m.group(2)) > 1 else m.group(2)
        total += n * _UNIT.get(u, _UNIT.get(u[:3], 60))
        found = True
    return int(total) if found and total > 0 else None


def parse_when(text, now=None):
    """Find a date/time in text. Returns (datetime or None, text_without_time)."""
    now = now or dt.datetime.now()
    t = text.lower()
    secs = None
    m = re.search(r"\bin\s+((?:\d+|\w+)(?:\.\d+)?\s*(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)(?:\s*(?:and\s*)?\d+\s*(?:minutes?|mins?|seconds?))?)", t)
    if m:
        secs = parse_duration(m.group(1))
        if secs:
            return now + dt.timedelta(seconds=secs), (t[:m.start()] + t[m.end():]).strip()
    day = now.date()
    for word, off in (("tomorrow", 1), ("today", 0), ("tonight", 0)):
        if re.search(rf"\b{word}\b", t):
            day = (now + dt.timedelta(days=off)).date()
            t = re.sub(rf"\b{word}\b", " ", t)
    mm = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", t)
    if mm:
        month = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].index(mm.group(2)) + 1
        try:
            day = dt.date(now.year, month, int(mm.group(1)))
            if day < now.date():
                day = dt.date(now.year + 1, month, int(mm.group(1)))
        except ValueError:
            pass
        t = t[:mm.start()] + " " + t[mm.end():]
    tm = re.search(r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b|\bat\s+(\d{1,2})(?::(\d{2}))?\b|\b(\d{1,2}):(\d{2})\b", t)
    if not tm:
        return None, text
    if tm.group(1):
        h, mi, ap = int(tm.group(1)), int(tm.group(2) or 0), tm.group(3).replace(".", "")
        h = (h % 12) + (12 if ap == "pm" else 0)
    elif tm.group(4):
        h, mi = int(tm.group(4)), int(tm.group(5) or 0)
    else:
        h, mi = int(tm.group(6)), int(tm.group(7))
    if h > 23 or mi > 59:
        return None, text
    when = dt.datetime.combine(day, dt.time(h, mi))
    if when <= now and not mm and "tomorrow" not in text.lower():
        when += dt.timedelta(days=1)
    rest = (t[:tm.start()] + " " + t[tm.end():])
    return when, re.sub(r"\s+", " ", rest).strip()


class Scheduler:
    """Background ticker. `on_event(dict)` is called from the scheduler thread."""

    def __init__(self, on_event):
        self.on_event = on_event
        self.timers = {}          # id -> {"label","ends","seconds"}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="scheduler")
        self._thread.start()

    # ---- timers
    def add_timer(self, seconds, label="Timer"):
        tid = uuid.uuid4().hex[:6]
        with self._lock:
            self.timers[tid] = {"id": tid, "label": label, "seconds": int(seconds), "ends": time.time() + seconds}
        return self.timers[tid]

    def stop_timers(self):
        with self._lock:
            n = len(self.timers)
            self.timers.clear()   # in-memory countdowns only, no user data
        return n

    def stop_timer(self, tid):
        """Stop one running countdown (an in-memory timer - no stored data is touched)."""
        with self._lock:
            return self.timers.pop(tid, None) is not None

    def mark_done(self, rid):
        """Mark a reminder as done. It stays in reminders.json (nothing is removed)."""
        with self._lock:
            items = self._read()
            hit = False
            for r in items:
                if r.get("id") == rid and not r.get("done"):
                    r["done"], hit = True, True
                    r["done_at"] = dt.datetime.now().isoformat(timespec="minutes")
            if hit:
                self._write(items)
            return hit

    def active_timers(self):
        with self._lock:
            return sorted(self.timers.values(), key=lambda t: t["ends"])

    # ---- reminders (persisted, append-only; finished ones are flagged done)
    def _read(self):
        try:
            with open(REMINDERS_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def _write(self, items):
        tmp = str(REMINDERS_PATH) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2)
        os.replace(tmp, REMINDERS_PATH)

    def add_reminder(self, when: dt.datetime, text: str):
        with self._lock:
            items = self._read()
            item = {"id": uuid.uuid4().hex[:8], "when": when.isoformat(timespec="minutes"),
                    "text": text, "done": False}
            items.append(item)
            self._write(items)
        return item

    def upcoming(self):
        return sorted([r for r in self._read() if not r.get("done")], key=lambda r: r["when"])

    def _run(self):
        while not self._stop.wait(1.0):
            try:
                now = time.time()
                fired = []
                with self._lock:
                    for tid, t in list(self.timers.items()):
                        if now >= t["ends"]:
                            fired.append(t)
                            del self.timers[tid]
                for t in fired:
                    self.on_event({"type": "timer_done", "label": t["label"], "seconds": t["seconds"]})
                if int(now) % 5 == 0:
                    due = []
                    with self._lock:
                        items = self._read()
                        changed = False
                        for r in items:
                            if not r.get("done") and dt.datetime.fromisoformat(r["when"]) <= dt.datetime.now():
                                r["done"] = True
                                due.append(r)
                                changed = True
                        if changed:
                            self._write(items)
                    for r in due:
                        self.on_event({"type": "reminder", "text": r["text"], "when": r["when"]})
            except Exception as e:
                log.warning("scheduler error: %s", e)

    def shutdown(self):
        self._stop.set()
