# -*- coding: utf-8 -*-
"""WhatsApp / Telegram automation: it must never type into the wrong window, and must report what really happened."""
import sys
import types

import pytest

from Backend.integrations import Messenger


class FailSafeException(Exception):
    pass


class FakeGui:
    def __init__(self):
        self.calls, self.FAILSAFE, self.pos = [], True, (500, 400)
        self.fail_on = None

    def _rec(self, *c):
        if self.fail_on == c[0]:
            raise FailSafeException("fail-safe")
        self.calls.append(c)

    def hotkey(self, *k):
        self._rec("hotkey", *k)

    def press(self, k):
        self._rec("press", k)

    def write(self, t, interval=0):
        self._rec("write", t)

    def position(self):
        return self.pos

    def size(self):
        return (1920, 1080)

    def moveTo(self, x, y, duration=0):
        self.calls.append(("moveTo", x, y))
        self.pos = (x, y)


@pytest.fixture()
def env(monkeypatch):
    gui = FakeGui()
    mod = types.ModuleType("pyautogui")
    for n in ("hotkey", "press", "write", "position", "size", "moveTo"):
        setattr(mod, n, getattr(gui, n))
    mod.FAILSAFE = True
    monkeypatch.setitem(sys.modules, "pyautogui", mod)
    state = {"fg_ok": True, "window": types.SimpleNamespace(hwnd=1, process="WhatsApp.exe", title="WhatsApp"), "focused": [], "started": []}
    monkeypatch.setattr(Messenger, "IS_WIN", True)
    monkeypatch.setattr(Messenger, "_find_window", lambda tokens: state["window"])
    monkeypatch.setattr(Messenger, "_foreground_ok", lambda tokens: state["fg_ok"])
    monkeypatch.setattr(Messenger.WC, "focus", lambda h: state["focused"].append(h))
    monkeypatch.setattr(Messenger, "_paste", lambda text: gui.calls.append(("paste", text)))
    monkeypatch.setattr(Messenger.time, "sleep", lambda s: None)
    monkeypatch.setattr(Messenger.os, "startfile", lambda p: state["started"].append(p), raising=False)
    return gui, state


def test_happy_path_searches_opens_the_chat_pastes_and_sends(env):
    gui, state = env
    ok, msg = Messenger.send("whatsapp", "Dhruv", "hello")
    assert ok and "Dhruv" in msg and "can't see whether it was delivered" in msg
    seq = [c for c in gui.calls if c[0] != "moveTo"]
    assert seq == [("hotkey", "ctrl", "f"), ("paste", "Dhruv"), ("press", "down"), ("press", "enter"), ("paste", "hello"), ("press", "enter")]


def test_it_never_types_when_the_app_is_not_in_front(env):
    """The old script typed the message and Enter into whatever was focused (a terminal would have run it)."""
    gui, state = env
    state["fg_ok"] = False
    ok, msg = Messenger.send("whatsapp", "Dhruv", "rm -rf /")
    assert not ok and "never type into other windows" in msg
    assert gui.calls == [] and state["focused"]                    # it tried to bring the app forward, then stopped without a single keystroke


def test_it_stops_if_the_app_loses_focus_halfway(env, monkeypatch):
    gui, state = env
    seen = iter([True, True, False, False])                         # focus is fine for the search, then something steals it
    monkeypatch.setattr(Messenger, "_foreground_ok", lambda tokens: next(seen, False))
    ok, msg = Messenger.send("whatsapp", "Dhruv", "secret message")
    assert not ok and ("paste", "secret message") not in gui.calls and ("press", "enter") not in gui.calls


def test_an_app_that_does_not_open_means_nothing_is_typed(env, monkeypatch):
    gui, state = env
    state["window"] = None
    monkeypatch.setattr(Messenger.time, "time", iter(range(0, 10000, 5)).__next__)    # the wait loop times out immediately
    ok, msg = Messenger.send("telegram", "Mom", "hi")
    assert not ok and "didn't open" in msg and gui.calls == [] and state["started"] == ["tg://"]


def test_the_mouse_corner_failsafe_is_explained_not_a_traceback(env):
    gui, state = env
    gui.fail_on = "hotkey"
    ok, msg = Messenger.send("whatsapp", "Dhruv", "hello")
    assert not ok and "top-left corner" in msg and "emergency brake" in msg


def test_a_pointer_parked_in_the_corner_is_moved_first(env):
    gui, state = env
    gui.pos = (0, 0)
    Messenger.send("whatsapp", "Dhruv", "hello")
    assert gui.calls[0] == ("moveTo", 960, 540)


def test_missing_details_and_unknown_apps(env):
    assert not Messenger.send("whatsapp", "", "x")[0] and not Messenger.send("whatsapp", "x", "")[0]
    assert "WhatsApp or Telegram" in Messenger.send("signal", "x", "y")[1]
