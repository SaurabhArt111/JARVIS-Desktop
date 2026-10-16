# -*- coding: utf-8 -*-
"""Conversational brain with persistent (append-only) memory.

Two fixes live here:
* History is stored with a timestamp (`ts`) but ONLY `role` + `content` are ever sent to an AI provider. (Groq rejected the extra
  field with a 400 error, so chat quietly fell back to another AI or failed.)
* Memory is shared. Every turn - including commands like "remind me ..." - is remembered by the Engine, so the chat AI and the
  command router both see what really happened. The system prompt also carries live data (reminders, notes, timers).
"""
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


def _wire(msgs):
    """What providers may see: role + content only (no timestamps or other fields). Neighbouring messages from the same side
    (e.g. the greeting followed by another Jarvis line) are merged, because some providers insist on alternating roles."""
    out = []
    for m in msgs:
        role, content = m.get("role"), str(m.get("content", "")).strip()
        if role not in ("user", "assistant") or not content:
            continue
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n" + content
        else:
            out.append({"role": role, "content": content})
    return out


def history():
    with _lock:
        return _wire(_load())


def recent(n=8):
    """The last n turns, safe to send to any provider (used by the command router too)."""
    with _lock:
        return _wire(_load()[-n:])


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


def system_prompt(world: str = "") -> str:
    u, a = Config.username(), Config.assistant_name()
    now = datetime.datetime.now()
    return (
        f"You are {a}, a fast, capable voice and text desktop assistant (in the spirit of JARVIS) for {u}.\n"
        "Rules:\n"
        "- Be concise: 1-3 short sentences unless the user asks for detail. No markdown asterisks. No emojis.\n"
        "- Speak naturally; the reply may be read aloud. Address the user as 'Sir' only occasionally.\n"
        "- Reply in English even if the input is in another language.\n"
        "- You are one part of a larger assistant. Other parts (not you) run the commands; you only talk. \n"
        "- Never claim to have done something. You did not open, launch, play, close, mute, add, save, move or schedule anything in this reply - \n"
        "  so never write \"Opening X\", \"Launching X\", \"Playing X\" or \"I've set ...\". If the user says what they are about to do, answer like a person, and \n"
        "  tell them to say the command (for example: \"Say 'open GTA V' and I'll start it.\").\n"
        "- You CANNOT delete, erase, uninstall or remove files, folders, apps, history or data. If asked, "
        "politely say that capability is disabled.\n"
        "- No medical, legal or financial advice beyond general information.\n"
        "- Your creator is Saurabh Surendrakumar Maurya (mention only if asked).\n"
        f"Current local time: {now.strftime('%A %d %B %Y, %I:%M %p')}.\n\n"
        + (world or "")
    )


_clean_re = re.compile(r"</?s>|<br\s*/?>")


def clean(text: str) -> str:
    text = _clean_re.sub("", text or "")
    text = text.replace("**", "").replace("*", "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def ChatBot(query: str, world: str = "") -> str:
    """Answer `query` (raises LLM.LLMError on failure). `world` = Backend.Context.block(...): capabilities + live state.
    The Engine records the turn in memory afterwards (see remember_turn), so nothing is stored twice."""
    query = (query or "").strip()
    if not query:
        return "I didn't catch that. Could you say it again?"
    with _lock:
        ctx = _wire(_load()[-CONTEXT_TURNS:]) + [{"role": "user", "content": query}]
    return clean(LLM.chat([{"role": "system", "content": system_prompt(world)}] + ctx, temperature=0.7, max_tokens=900))


def remember_turn(user_text: str, assistant_text: str):
    """Record one full exchange (chat answers AND command results), so every AI sees the same conversation."""
    if user_text and assistant_text:
        remember("user", user_text)
        remember("assistant", assistant_text)
