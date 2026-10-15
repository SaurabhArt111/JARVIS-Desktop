# -*- coding: utf-8 -*-
"""Timers and reminders. Reminders persist to Data/reminders.json and are only
ever marked as done / cancelled / rescheduled - never removed. The time parser lives in Backend/TimeParse.py."""
import datetime as dt
import json
import os
import re
import threading
import time
import uuid

from Backend.Config import REMINDERS_PATH, log

from Backend.TimeParse import parse_duration, parse_when   # noqa: E402,F401  (re-exported: Skills / Engine use these names)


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
                data = json.load(f)
            return data if isinstance(data, list) else []
        except FileNotFoundError:
            return []
        except Exception as e:
            log.warning("reminders.json is unreadable (%s); keeping a copy before continuing", e)
            try:
                os.replace(REMINDERS_PATH, str(REMINDERS_PATH) + f".corrupt-{int(time.time())}")
            except Exception:
                pass
            return []

    def _write(self, items):
        tmp = str(REMINDERS_PATH) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2)
        os.replace(tmp, REMINDERS_PATH)

    def add_reminder(self, when: dt.datetime, text: str, note_id: str = None):
        with self._lock:
            items = self._read()
            item = {"id": uuid.uuid4().hex[:8], "when": when.isoformat(timespec="minutes"),
                    "text": text, "done": False, "created": dt.datetime.now().isoformat(timespec="minutes")}
            if note_id:
                item["note_id"] = note_id
            items.append(item)
            self._write(items)
        return item

    def upcoming(self):
        return sorted([r for r in self._read() if not r.get("done")], key=lambda r: r["when"])

    def all_reminders(self):
        """Every reminder ever made (done and cancelled ones included), oldest first."""
        return sorted(self._read(), key=lambda r: r.get("when", ""))

    def recent_done(self, n=5):
        done = [r for r in self._read() if r.get("done")]
        return sorted(done, key=lambda r: r.get("when", ""), reverse=True)[:n]

    def get_reminder(self, rid):
        return next((r for r in self._read() if r.get("id") == rid), None)

    def _update(self, rid, fn):
        with self._lock:
            items = self._read()
            for r in items:
                if r.get("id") == rid:
                    fn(r)
                    self._write(items)
                    return dict(r)
        return None

    def reschedule(self, rid, when: dt.datetime):
        """Move a reminder to a new time. A reminder that already fired comes back to life. The old time is kept in `history`."""
        def fn(r):
            r.setdefault("history", []).append({"when": r.get("when"), "text": r.get("text"), "changed": dt.datetime.now().isoformat(timespec="minutes")})
            r["when"] = when.isoformat(timespec="minutes")
            r["done"] = False
            r.pop("done_at", None)
            r.pop("cancelled", None)
        return self._update(rid, fn)

    def set_text(self, rid, text: str):
        def fn(r):
            r.setdefault("history", []).append({"when": r.get("when"), "text": r.get("text"), "changed": dt.datetime.now().isoformat(timespec="minutes")})
            r["text"] = text
        return self._update(rid, fn)

    def cancel(self, rid):
        """Cancel = flag it. The reminder stays in reminders.json (nothing is deleted)."""
        def fn(r):
            r["done"], r["cancelled"] = True, True
            r["done_at"] = dt.datetime.now().isoformat(timespec="minutes")
        return self._update(rid, fn)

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
