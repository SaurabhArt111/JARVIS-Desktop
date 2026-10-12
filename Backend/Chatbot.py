# -*- coding: utf-8 -*-
"""Conversational brain with persistent (append-only) memory."""
import datetime
import json
import os
import re
import threading

from Backend import Config, LLM
from Backend.Config import CHATLOG_PATH, log

_lock = threading.Lock()
_messages = None
CONTEXT_TURNS = 16


def _load():
    global _messages
    if _messages is None:
        try:
            with open(CHATLOG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            _messages = [m for m in data if isinstance(m, dict) and m.get("role") in ("user", "assistant")]
        except Exception:
            _messages = []
    return _messages


def history():
    with _lock:
        return list(_load())


def _save():
    try:
        tmp = str(CHATLOG_PATH) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_messages, f, indent=2, ensure_ascii=False)
        os.replace(tmp, CHATLOG_PATH)
    except Exception as e:
        log.warning("Could not save chat log: %s", e)


def remember(role: str, content: str):
    with _lock:
        _load().append({"role": role, "content": content})
        _save()


def system_prompt() -> str:
    u, a = Config.username(), Config.assistant_name()
    now = datetime.datetime.now()
    return (
        f"You are {a}, a fast, capable voice and text desktop assistant (in the spirit of JARVIS) for {u}.\n"
        "Rules:\n"
        "- Be concise: 1-3 short sentences unless the user asks for detail. No markdown asterisks. No emojis.\n"
        "- Speak naturally; the reply may be read aloud. Address the user as 'Sir' only occasionally.\n"
        "- Reply in English even if the input is in another language.\n"
        "- You can open and control apps, windows and displays, adjust volume and brightness, set timers and "
        "reminders, take notes, search the web, write content and generate images - but only when the user "
        "asks via a command. Never claim to have done something you were not asked to do.\n"
        "- You CANNOT delete, erase, uninstall or remove files, folders, apps, history or data. If asked, "
        "politely say that capability is disabled.\n"
        "- No medical, legal or financial advice beyond general information.\n"
        "- Your creator is Saurabh Surendrakumar Maurya (mention only if asked).\n"
        f"Current local time: {now.strftime('%A %d %B %Y, %I:%M %p')}."
    )


_clean_re = re.compile(r"</?s>|<br\s*/?>")


def clean(text: str) -> str:
    text = _clean_re.sub("", text or "")
    text = text.replace("**", "").replace("*", "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def ChatBot(query: str) -> str:
    """Answer `query` (raises LLM.LLMError on failure)."""
    query = (query or "").strip()
    if not query:
        return "I didn't catch that. Could you say it again?"
    with _lock:
        msgs = _load()
        ctx = msgs[-CONTEXT_TURNS:] + [{"role": "user", "content": query}]
    answer = clean(LLM.chat([{"role": "system", "content": system_prompt()}] + ctx,
                            temperature=0.7, max_tokens=900))
    remember("user", query)
    remember("assistant", answer)
    return answer
