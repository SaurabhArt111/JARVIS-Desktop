# -*- coding: utf-8 -*-
"""First-layer decision model: classifies a request into one or more intents."""
import re

from Backend import LLM
from Backend.Config import log

funcs = ["exit", "general", "realtime", "open", "close", "play", "generate image", "system", "content",
         "google search", "youtube search", "reminder", "whatsapp to", "send message", "telegram to",
         "control", "blocked"]

_SPLIT = re.compile(r",\s*(?=(?:" + "|".join(re.escape(f) for f in sorted(funcs, key=len, reverse=True)) + r")\b)", re.I)

preamble = """You are a very accurate Decision-Making Model. Classify the user's request into one or more intents.
DO NOT answer the request. Output ONLY the intents, separated by commas, on one line.

Intents:
- general (query)        : can be answered by a chat model without live data (chat, knowledge, advice, maths, time/date, jokes).
- realtime (query)       : needs up-to-date info (news, weather, scores, prices, "who is" about a person/company, recent events).
- open (app or website)  : open an application or website. Several -> 'open a, open b'.
- close (app)            : close an application.
- play (song/video)      : play a song or video.
- generate image (prompt): create an image.
- system (task)          : volume up/down, mute, brightness up/down, screenshot, battery, bluetooth, cast, project.
- content (topic)        : write an email, code, essay, letter etc.
- google search (topic) / youtube search (topic)
- reminder (datetime message)
- whatsapp to (contact message) / send message (contact message) / telegram to (contact message)
- control (imperative)   : window, display, desktop and media control, rewritten as a short imperative. Examples:
    'switch to chrome', 'minimize spotify', 'maximize notepad', 'move chrome to display 2', 'snap vscode left',
    'show desktop', 'list windows', 'list displays', 'next window', 'play pause', 'next track', 'lock screen',
    'type hello world', 'press enter', 'scroll down', 'new tab'.
- blocked (query)        : the user wants to DELETE, erase, remove, uninstall, wipe or clear any file, folder, app, history or data.
- exit                   : goodbye / end conversation.

Rules: multiple tasks -> multiple intents ('open chrome and tell me a joke' -> 'open chrome, general tell me a joke').
If unsure -> 'general (query)'. Output nothing but the intents."""

_FEWSHOT = [
    {"role": "user", "content": "open chrome and tell me about mahatma gandhi"},
    {"role": "assistant", "content": "open chrome, general tell me about mahatma gandhi"},
    {"role": "user", "content": "move spotify to my second monitor"},
    {"role": "assistant", "content": "control move spotify to display 2"},
    {"role": "user", "content": "delete all my photos"},
    {"role": "assistant", "content": "blocked delete all my photos"},
    {"role": "user", "content": "who won the match yesterday"},
    {"role": "assistant", "content": "realtime who won the match yesterday"},
]


def FirstLayerDMM(prompt: str):
    """Return a list of intent strings. Raises LLM.LLMError if no AI is reachable."""
    raw = LLM.chat([{"role": "system", "content": preamble}] + _FEWSHOT +
                   [{"role": "user", "content": prompt}], temperature=0.0, max_tokens=200)
    raw = raw.replace("\n", " ").strip()
    parts = [p.strip() for p in _SPLIT.split(raw) if p.strip()]
    out = [p for p in parts if any(p.lower().startswith(f) for f in funcs)]
    if not out:
        log.info("DMM gave no usable intents for %r -> %r", prompt, raw)
        out = [f"general {prompt}"]
    return out
