# -*- coding: utf-8 -*-
"""The single-brain loop, driven by a scripted fake AI (no network, no Windows needed)."""
import datetime as dt

import pytest

from Backend import Agent, LLM, Scheduler, Tools
from Backend.LLM import AIMessage, ToolCall
from Backend.Result import Result


class Ctx:
    def __init__(self):
        self.scheduler = Scheduler.Scheduler(lambda e: None)
        outer = self

        class D:
            last_action = ""

            def note_action(self, x):
                self.last_action = x

            def waiting(self):
                return None
        self.dialog = D()
        self.mic = None

    def set_mic(self, on):
        self.mic = on

    def set_muted(self, m):
        pass


@pytest.fixture()
def ctx():
    c = Ctx()
    yield c
    c.scheduler.shutdown()


def script(monkeypatch, *turns):
    """Each turn is an AIMessage; they are returned in order. Also records what the AI was sent."""
    seen = []
    it = iter(turns)

    def fake(messages, tools, **kw):
        seen.append([dict(m) for m in messages])
        return next(it)
    monkeypatch.setattr(LLM, "chat_tools", fake)
    return seen


def test_one_message_many_actions_and_a_question(monkeypatch, ctx):
    """'what's on my display, put chrome and edge side by side, and what do you know about xyz' -> three tools in one step, then one answer."""
    calls = []

    def fake_window(a, c):
        calls.append(("window", a))
        r = Result("Chrome is on the left and Edge on the right of display 1." if a["action"] == "side_by_side" else "You have 3 windows open: Chrome, Edge, Code.",
                   card={"type": "windows", "items": []} if a["action"] == "list" else {"type": "window", "title": "x", "process": "chrome.exe", "display": 1})
        return Tools.Outcome(True, r.text, r, a["action"] == "list")

    def fake_search(a, c):
        calls.append(("web_search", a))
        return Tools.Outcome(True, "Web results: xyz is a placeholder name.", Result("Searched the web.", kind="info"), True)
    monkeypatch.setitem(Tools.HANDLERS, "window", fake_window)
    monkeypatch.setitem(Tools.HANDLERS, "web_search", fake_search)
    seen = script(monkeypatch,
                  AIMessage("", [ToolCall("window", {"action": "list"}), ToolCall("window", {"action": "side_by_side", "app": "chrome", "app2": "edge"}),
                                 ToolCall("web_search", {"query": "xyz"})]),
                  AIMessage("You have Chrome, Edge and Code open. I've put Chrome and Edge side by side. As for xyz, it's a placeholder name."))
    steps = []
    r = Agent.run("hey jarvis what's on my display and can you make chrome side by side to microsoft edge and what do you know about xyz", ctx,
                  on_step=lambda t, n: steps.append(n))
    assert [c[0] for c in calls] == ["window", "window", "web_search"]
    assert "side by side" in r.text and r.ok and r.kind == "action"
    assert steps == ["window", "window", "web_search"]
    # the second AI call saw all three tool results, in one conversation
    tool_msgs = [m for m in seen[1] if m["role"] == "tool"]
    assert len(tool_msgs) == 3 and "placeholder" in tool_msgs[2]["content"]


def test_plain_chat_needs_no_tools(monkeypatch, ctx):
    script(monkeypatch, AIMessage("Quantum computing uses qubits that can be in several states at once."))
    r = Agent.run("explain quantum computing simply", ctx)
    assert r.kind == "chat" and "qubits" in r.text and r.card is None


def test_fast_path_skips_the_second_ai_call(monkeypatch, ctx):
    n = []
    monkeypatch.setitem(Tools.HANDLERS, "open", lambda a, c: Tools.Outcome(True, "Opened Chrome.", Result("Opened Chrome.")))
    monkeypatch.setattr(LLM, "chat_tools", lambda *a, **k: (n.append(1), AIMessage("Opening Chrome for you, sir.", [ToolCall("open", {"target": "chrome"})]))[1])
    r = Agent.run("open chrome", ctx)
    assert len(n) == 1 and r.text.startswith("Opening Chrome")


def test_info_tools_always_go_back_to_the_ai(monkeypatch, ctx):
    """A list result must be read by the AI before it answers (even if it wrote text next to the call)."""
    seen = script(monkeypatch,
                  AIMessage("Let me check.", [ToolCall("reminder", {"action": "list", "day": "today", "time": "15:30"})]),
                  AIMessage("Yes, you have a reminder at 3:30 PM today: continue on Claude."))
    ctx.scheduler.add_reminder(dt.datetime.now().replace(hour=23, minute=59), "x")      # something to list
    r = Agent.run("is their any reminder for 3:30pm today ?", ctx)
    assert len(seen) == 2 and "3:30" in r.text


def test_reminder_question_with_a_typo_is_answered_from_real_data(monkeypatch, ctx):
    """The exact message from the bug report: the AI calls reminder/list (not a regex) and the tool answers YES when it exists."""
    today = dt.datetime.now().replace(hour=15, minute=30, second=0, microsecond=0)
    if today < dt.datetime.now():
        today = today + dt.timedelta(days=1)
    ctx.scheduler.add_reminder(today, "continue on claude on Null Coder Id")
    out = Tools.execute("reminder", {"action": "list", "day": today.date().isoformat(), "time": "15:30"}, ctx)
    assert out.ok and out.text.startswith("YES") and "continue on claude" in out.text
    out = Tools.execute("reminder", {"action": "list", "day": today.date().isoformat(), "time": "16:45"}, ctx)
    assert out.text.startswith("NO")


def test_false_claims_are_caught(monkeypatch, ctx):
    """The AI says 'Opening Chrome' without calling a tool -> it is told off once and must call the tool."""
    monkeypatch.setitem(Tools.HANDLERS, "open", lambda a, c: Tools.Outcome(True, "Opened Chrome.", Result("Opened Chrome.")))
    seen = script(monkeypatch,
                  AIMessage("Opening Chrome now."),
                  AIMessage("", [ToolCall("open", {"target": "chrome"})]),
                  AIMessage("Chrome is open."))
    r = Agent.run("open chrome", ctx)
    assert r.text == "Chrome is open." and len(seen) == 3


def test_blocked_actions_are_reported_not_hidden(monkeypatch, ctx):
    seen = script(monkeypatch,
                  AIMessage("", [ToolCall("close", {"app": "terminal"})]),
                  AIMessage("I can't close terminals - it could stop me. Please close it yourself."))
    r = Agent.run("close terminal", ctx)
    assert r.kind == "blocked" and "terminal" in r.text.lower()
    assert "BLOCKED" in [m for m in seen[1] if m["role"] == "tool"][0]["content"]


def test_duplicate_tool_calls_are_not_repeated(monkeypatch, ctx):
    n = []
    monkeypatch.setitem(Tools.HANDLERS, "open", lambda a, c: (n.append(1), Tools.Outcome(True, "Opened.", Result("Opened.")))[1])
    script(monkeypatch,
           AIMessage("", [ToolCall("open", {"target": "chrome"})]),
           AIMessage("", [ToolCall("open", {"target": "chrome"})]),
           AIMessage("Chrome is open."))
    Agent.run("open chrome", ctx)
    assert len(n) == 1


def test_step_limit_stops_a_runaway_loop(monkeypatch, ctx):
    monkeypatch.setitem(Tools.HANDLERS, "calculate", lambda a, c: Tools.Outcome(True, "ok", Result("ok"), True))
    i = iter(range(100))
    monkeypatch.setattr(LLM, "chat_tools", lambda *a, **k: AIMessage("", [ToolCall("calculate", {"expression": str(next(i))})]))
    r = Agent.run("loop", ctx)
    assert r.text      # never hangs, always answers


def test_two_websites_one_card_one_direct_open(monkeypatch, ctx):
    def fake_open(a, c):
        u = "https://" + a["target"] + ".com"
        return Tools.Outcome(True, "Opening.", Result("Opening.", card={"type": "browse", "url": u, "title": a["target"]}))
    monkeypatch.setitem(Tools.HANDLERS, "open", fake_open)
    script(monkeypatch, AIMessage("Opening both.", [ToolCall("open", {"target": "youtube"}), ToolCall("open", {"target": "github"})]))
    r = Agent.run("open youtube and github", ctx)
    assert r.card["type"] == "browse" and r.card["url"].endswith("youtube.com") and r.extra["open_now"] == ["https://github.com"]
