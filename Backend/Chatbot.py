# -*- coding: utf-8 -*-
"""Conversational brain with persistent (append-only) memory."""
import datetime
import json
import re
import threading

from Backend import Config, LLM
from Backend.Config import CHATLOG_PATH, log

_lock = threading.Lock()
_messages = None
CONTEXT_TURNS = 16


JSONL_PATH = CHATLOG_PATH.with_suffix(".jsonl")
MAX_IN_MEMORY = 300


def _load():
    """History = legacy ChatLog.json (read-only) + ChatLog.jsonl (append-only). Only the tail is kept in memory."""
    global _messages
    if _messages is None:
        msgs = []
        try:
            with open(CHATLOG_PATH, "r", encoding="utf-8") as f:
                msgs += [m for m in json.load(f) if isinstance(m, dict) and m.get("role") in ("user", "assistant")]
        except Exception:
            pass
        try:
            with open(JSONL_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        m = json.loads(line)
                        if m.get("role") in ("user", "assistant"):
                            msgs.append(m)
                    except Exception:
                        continue          # a corrupt line never breaks the history
        except FileNotFoundError:
            pass
        except Exception as e:
            log.warning("Could not read chat log: %s", e)
        _messages = msgs[-MAX_IN_MEMORY:]
    return _messages


def history():
    with _lock:
        return list(_load())


def remember(role: str, content: str):
    with _lock:
        _load().append({"role": role, "content": content})
        del _messages[:-MAX_IN_MEMORY]
        try:
            with open(JSONL_PATH, "a", encoding="utf-8") as f:    # append-only: never rewrites or truncates
                f.write(json.dumps({"role": role, "content": content, "ts": datetime.datetime.now().isoformat(timespec="seconds")},
                                   ensure_ascii=False) + "\n")
        except Exception as e:
            log.warning("Could not save chat log: %s", e)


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
