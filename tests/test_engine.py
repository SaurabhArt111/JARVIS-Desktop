# -*- coding: utf-8 -*-
"""Engine end-to-end with a fake AI: routing, offline fallback, duplicate guard, mute state."""
import time

import pytest
from PyQt5.QtCore import QCoreApplication

from Backend.core import Config
from Backend.ai import LLM, Tools
from Backend.voice import TextToSpeech
from Backend.ai.LLM import AIMessage, LLMError, ToolCall
from Backend.core.Result import Result


@pytest.fixture(scope="module")
def app():
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.fixture()
def engine(app, monkeypatch):
    monkeypatch.setattr(TextToSpeech, "warmup", lambda *a, **k: None)
    monkeypatch.setattr(TextToSpeech, "speak", lambda *a, **k: True)
    from Backend.core.Engine import Engine
    e = Engine()
    yield e
    e.shutdown()


def collect(engine, app, text, source="text", wait=3.0):
    got = []
    engine.assistantSaid.connect(got.append)
    engine.submit(text, source)
    end = time.time() + wait
    while not got and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    engine.assistantSaid.disconnect(got.append)
    return got


def test_agent_answers_and_acts(engine, app, monkeypatch):
    ran = []
    monkeypatch.setitem(Tools.HANDLERS, "open", lambda a, c: (ran.append(a), Tools.Outcome(True, "Opened Chrome.", Result("Opened Chrome.")))[1])
    monkeypatch.setattr(LLM, "chat_tools", lambda *a, **k: AIMessage("Opening Chrome for you.", [ToolCall("open", {"target": "chrome"})]))
    got = collect(engine, app, "hey jarvis open chrome")
    assert got and got[0].text.startswith("Opening Chrome") and ran == [{"target": "chrome"}]


def test_no_ai_falls_back_to_the_offline_parser(engine, app, monkeypatch):
    def boom(*a, **k):
        raise LLMError("No AI is connected yet.", "no_key")
    monkeypatch.setattr(LLM, "chat_tools", boom)
    got = collect(engine, app, "what time is it")
    assert got and got[0].ok and got[0].extra.get("offline") and ":" in got[0].text


def test_no_ai_and_not_a_command_reports_the_problem(engine, app, monkeypatch):
    def boom(*a, **k):
        raise LLMError("No AI is connected yet.", "no_key")
    monkeypatch.setattr(LLM, "chat_tools", boom)
    got = collect(engine, app, "tell me about black holes")
    assert got and not got[0].ok and "No AI" in got[0].text


def test_a_question_from_the_ai_keeps_the_mic_open(engine, app, monkeypatch):
    monkeypatch.setattr(LLM, "chat_tools", lambda *a, **k: AIMessage("What time should I remind you?"))
    got = collect(engine, app, "remind me to call mom")
    assert got[0].extra.get("expect_reply")


def test_duplicate_submits_run_once(engine, app, monkeypatch):
    n = []
    monkeypatch.setattr(LLM, "chat_tools", lambda *a, **k: (n.append(1), AIMessage("ok"))[1])
    got = []
    engine.assistantSaid.connect(got.append)
    engine.submit("tell me a joke", "text")
    engine.submit("tell me a joke", "text")                 # the double submit seen in the bug report
    end = time.time() + 2
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    assert len(n) == 1 and len(got) == 1


def test_delete_requests_never_reach_the_ai(engine, app, monkeypatch):
    called = []
    monkeypatch.setattr(LLM, "chat_tools", lambda *a, **k: called.append(1) or AIMessage("x"))
    got = collect(engine, app, "delete all my files")
    assert got and got[0].kind == "blocked" and not called


def test_mute_state_is_remembered_and_announced(engine, app):
    seen = []
    engine.mutedChanged.connect(seen.append)
    engine.set_muted(True)
    assert engine.muted and Config.flag("VoiceMuted", False) and seen == [True]
    assert not engine.island_voice()
    engine.set_island_voice(True)                         # the island's speaker button un-mutes and allows speaking
    assert not engine.muted and engine.island_voice()
    engine.set_island_voice(False)
    assert not engine.island_voice()


def test_interrupting_jarvis_stops_its_voice_and_tells_the_ai(engine, monkeypatch):
    stopped = []
    monkeypatch.setattr(TextToSpeech, "stop", lambda: stopped.append(1))
    engine._on_barge()
    assert stopped and engine._was_interrupted()
    assert "interrupted" in engine._world()


def test_a_spoken_answer_keeps_the_mic_open_for_a_follow_up(engine, app, monkeypatch):
    armed = []
    monkeypatch.setattr(engine.hub, "arm_command", lambda seconds=8.0, quiet=False: armed.append((seconds, quiet)))
    monkeypatch.setattr(engine.hub, "enabled", True)
    monkeypatch.setattr(LLM, "chat_tools", lambda *a, **k: AIMessage("It's sunny and 28 degrees.", []))
    Config.save({"FollowUp": "On"})
    collect(engine, app, "how's the weather", source="voice")
    end = time.time() + 3
    while not armed and time.time() < end:
        app.processEvents(); time.sleep(0.02)
    assert armed and armed[0] == (6.0, True)                     # a quiet follow-up window, no wake word needed
    armed.clear()
    Config.save({"FollowUp": "Off"})
    collect(engine, app, "and tomorrow", source="voice")
    time.sleep(1.0)
    assert armed == []
    Config.save({"FollowUp": "On"})
