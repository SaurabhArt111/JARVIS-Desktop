# -*- coding: utf-8 -*-
"""Understand, then act: what the command reader proposes is checked against the user's own words. The first two cases are the real ones
that went wrong (the small model shortened the reminder text, and copied the time of Jarvis' previous answer)."""
import datetime as dt
import json

import pytest

from Backend.ai import Brain, Chatbot, Interpreter, Tools, Understand
from Backend.ai.Tools import Outcome
from Backend.core import Config
from Backend.core.Dialog import Dialog
from Backend.core.Result import Result

NOW = dt.datetime(2026, 10, 31, 11, 44)


@pytest.mark.parametrize("text,model,want", [
    ("set reminder for 2:00 p.m. to continue on Jarvis Android and dxc control", {"action": "add", "text": "set reminder for 2:00 p.m.", "when": "2:00 pm"},
     {"text": "continue on Jarvis Android and dxc control", "when": "2026-10-31T14:00"}),
    ("reminder for 2:20 continue on Jarvis Android setup", {"action": "add", "text": "2:20", "when": "2:00 pm"},
     {"text": "continue on Jarvis Android setup", "when": "2026-10-31T14:20"}),
    ("remind me on friday at 6 pm about the meeting with dina", {"action": "add", "text": "meeting", "when": "6 pm"},
     {"text": "the meeting with dina", "when": "2026-11-06T18:00"}),
    ("remind me every day at 9 am to drink water", {"action": "add", "text": "drink water", "when": "9 am"},
     {"text": "drink water", "when": "2026-11-01T09:00", "repeat": "daily"}),
    ("remind me to call mom at 5", {"action": "add", "text": "call mom", "when": "5"}, {"text": "call mom", "when": "2026-10-31T17:00"}),
])
def test_reminders_take_time_and_text_from_the_request(text, model, want):
    args, q = Understand.ground("reminder", model, text, NOW)
    assert q == ""
    for k, v in want.items():
        assert args[k] == v


def test_a_good_model_answer_is_kept():
    args, _ = Understand.ground("reminder", {"action": "add", "text": "call mom about the tickets", "when": "5 pm"}, "remind me at 5 pm to call mom about the tickets", NOW)
    assert args["text"] == "call mom about the tickets"


@pytest.mark.parametrize("text,question", [("remind me at 5 pm", "What should I remind you about?"),
                                           ("remind me to water the plants", "When should I remind you to water the plants?")])
def test_missing_details_become_a_question(text, question):
    assert Understand.ground("reminder", {"action": "add"}, text, NOW)[1] == question


def test_tasks_notes_and_timers_are_grounded_too():
    a, _ = Understand.ground("task", {"action": "add", "title": "bank"}, "add a task to call the bank on friday", NOW)
    assert a["title"] == "call the bank" and a["due"] == "2026-11-06"
    a, _ = Understand.ground("note", {"action": "add", "text": "wifi"}, "make a note that the wifi password is tiger123", NOW)
    assert a["text"] == "the wifi password is tiger123"
    a, _ = Understand.ground("timer", {"action": "start", "duration": "5 minutes"}, "set a timer for ten minutes", NOW)
    assert a["seconds"] == 600


def test_the_reader_never_sees_jarvis_own_answers_and_gets_similar_examples():
    recent = [{"role": "user", "content": "set reminder for 2:00 pm to test"}, {"role": "assistant", "content": "Reminder set for 2:00 PM today."}]
    req = Interpreter._request("reminder for 2:20 continue on Jarvis Android setup", recent)
    assert "2:00 PM today" not in req and "earlier request" not in req                 # no reference words: no history at all
    assert "Similar requests" in req and "reminder" in req.split("Now this one")[0]
    req2 = Interpreter._request("move it to 3 pm", recent)
    assert "earlier request: set reminder for 2:00 pm to test" in req2 and "Reminder set for" not in req2


def test_brain_asks_then_finishes_the_same_request(monkeypatch):
    class Ctx:
        scheduler = None
        dialog = Dialog()
    ran = []
    monkeypatch.setattr(Brain.Context, "block", lambda *a, **k: "")
    monkeypatch.setattr(Chatbot, "recent", lambda n=8: [])
    monkeypatch.setattr(Interpreter, "available", lambda: True)
    monkeypatch.setattr(Tools, "execute", lambda n, a, c: ran.append((n, a)) or Outcome(True, "ok", Result(f"Reminder set: {a.get('text')}.")))
    monkeypatch.setattr(Interpreter, "read", lambda text, recent=None, timeout=25: Interpreter.parse(json.dumps(
        {"kind": "command", "calls": [{"tool": "reminder", "args": {"action": "add", "when": "5 pm"}}]})))
    Config.save({"AIMode": "auto"})
    ctx = Ctx()
    r = Brain.think("remind me at 5 pm", ctx)
    assert r.text == "What should I remind you about?" and ran == [] and r.extra["expect_reply"]
    r = ctx.dialog.resume("call mom", ctx)
    assert ran and ran[0][1]["text"] == "call mom" and ran[0][1]["when"].endswith("17:00")
