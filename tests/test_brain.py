# -*- coding: utf-8 -*-
"""The brain: the Quick model's reading of a request (Interpreter) and what the brain does with it - run tools, talk, search, or hand
harder work to the agent - with automatic switching when the local AI is missing."""
import json

import pytest

from Backend.ai import Agent, Brain, Chatbot, Interpreter, LLM, Tools
from Backend.ai.Tools import Outcome
from Backend.core import Config
from Backend.core.Result import Result


class Ctx:
    scheduler = None
    dialog = None


@pytest.fixture()
def brain(monkeypatch):
    monkeypatch.setattr(Brain.Context, "block", lambda *a, **k: "")
    monkeypatch.setattr(Chatbot, "recent", lambda n=8: [])
    ran = []
    monkeypatch.setattr(Tools, "execute", lambda name, args, ctx: ran.append((name, args)) or Outcome(True, f"{name} done", Result(f"Did {name}.", icon="check")))
    agent = []
    monkeypatch.setattr(Agent, "run", lambda text, ctx, on_step=None, world="": agent.append(text) or Result("agent answer", kind="chat"))
    chat = []
    monkeypatch.setattr(Chatbot, "ChatBot", lambda q, world="": chat.append(q) or "Hello! How can I help?")
    monkeypatch.setattr(Interpreter, "available", lambda: True)
    Config.save({"AIMode": "auto"})
    return {"ran": ran, "agent": agent, "chat": chat}


def say(monkeypatch, intent_json):
    monkeypatch.setattr(Interpreter, "read", lambda text, recent=None, timeout=25: Interpreter.parse(json.dumps(intent_json)))


# ------------------------------------------------------------------------------------------------ reading
def test_parse_keeps_only_real_tools_and_clean_arguments():
    i = Interpreter.parse('{"kind":"command","calls":[{"tool":"open","args":{"target":"chrome","bogus":"x"}},{"tool":"launch_rockets","args":{}},'
                          '{"tool":"timer","args":{"action":"start","seconds":"90"}}]}')
    assert i.kind == "command" and i.calls == [("open", {"target": "chrome"}), ("timer", {"action": "start", "seconds": 90})]


@pytest.mark.parametrize("raw,kind", [
    ('{"kind":"command","calls":[]}', "chat"),                                                      # a command with nothing to do is just talk
    ('{"kind":"command","calls":[{"tool":"save_document","args":{"title":"x","content":"y"}}]}', "complex"),   # real writing: the agent
    ('{"kind":"search","calls":[]}', "chat"),
    ('noise {"kind":"chat","calls":[]} noise', "chat"),                                              # tolerant when the engine couldn't force the shape
])
def test_parse_normalises_the_kind(raw, kind):
    assert Interpreter.parse(raw).kind == kind


def test_unreadable_answers_raise():
    for raw in ("", "no json here", '{"kind":"dance","calls":[]}'):
        with pytest.raises(ValueError):
            Interpreter.parse(raw)


def test_instructions_never_change_so_the_engine_can_cache_them():
    assert Interpreter.system_prompt() == Interpreter.system_prompt()
    s = Interpreter.schema()
    assert set(s["properties"]["calls"]["items"]["properties"]["tool"]["enum"]) == set(Tools.HANDLERS)
    for _, example in Interpreter.EXAMPLES + Interpreter.BANK:                                       # every example is valid for the parser
        Interpreter.parse(json.dumps(example))


# ------------------------------------------------------------------------------------------------ acting
def test_commands_run_straight_away_and_are_confirmed(brain, monkeypatch):
    say(monkeypatch, {"kind": "command", "calls": [{"tool": "open", "args": {"target": "chrome"}}, {"tool": "system", "args": {"action": "volume_set", "value": "40"}}]})
    res = Brain.think("open crome and set valium to 40", Ctx())
    assert brain["ran"] == [("open", {"target": "chrome"}), ("system", {"action": "volume_set", "value": "40"})]
    assert res.text == "Did open. Did system." and res.kind == "action" and not brain["agent"]


def test_missing_details_go_to_the_agent_which_can_ask(brain, monkeypatch):
    say(monkeypatch, {"kind": "command", "calls": [{"tool": "message", "args": {"to": "mom"}}]})       # no text: the agent asks for it
    assert Brain.think("message mom", Ctx()).text == "agent answer" and brain["ran"] == []


def test_conversation_goes_to_the_chat_model(brain, monkeypatch):
    say(monkeypatch, {"kind": "chat", "calls": []})
    res = Brain.think("how are you", Ctx())
    assert res.text == "Hello! How can I help?" and brain["chat"] == ["how are you"] and res.extra.get("expect_reply")


def test_search_results_are_put_into_words(brain, monkeypatch):
    say(monkeypatch, {"kind": "search", "calls": [{"tool": "web_search", "args": {"query": "match result"}}]})
    monkeypatch.setattr(LLM, "chat", lambda msgs, **k: "India won by five wickets.")
    assert Brain.think("who won the match", Ctx()).text == "India won by five wickets."


def test_hard_work_and_reader_trouble_go_to_the_agent(brain, monkeypatch):
    say(monkeypatch, {"kind": "complex", "calls": []})
    assert Brain.think("write a cover letter and save it", Ctx()).text == "agent answer"

    def broken(*a, **k):
        raise ValueError("garbled")
    monkeypatch.setattr(Interpreter, "read", broken)
    assert Brain.think("open chrome", Ctx()).text == "agent answer"


def test_without_local_ai_or_in_cloud_mode_the_agent_does_everything(brain, monkeypatch):
    say(monkeypatch, {"kind": "command", "calls": [{"tool": "open", "args": {"target": "chrome"}}]})
    monkeypatch.setattr(Interpreter, "available", lambda: False)
    assert Brain.think("open chrome", Ctx()).text == "agent answer" and brain["ran"] == []
    monkeypatch.setattr(Interpreter, "available", lambda: True)
    Config.save({"AIMode": "cloud"})
    assert Brain.think("open chrome", Ctx()).text == "agent answer"
    Config.save({"AIMode": "auto"})


def test_a_chat_answer_that_claims_an_action_is_handed_to_the_agent(brain, monkeypatch):
    say(monkeypatch, {"kind": "chat", "calls": []})
    monkeypatch.setattr(Chatbot, "ChatBot", lambda q, world="": "Opening Spotify now.")
    assert Brain.think("spotify please", Ctx()).text == "agent answer"
