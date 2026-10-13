# -*- coding: utf-8 -*-
"""First-layer decision model: classifies a request into one or more intents.

Robust against models that echo placeholders (e.g. the literal "(query)") or add commentary.
"""
import re

from Backend import LLM
from Backend.Config import log

funcs = ["exit", "general", "realtime", "open", "close", "play", "generate image", "system", "content",
         "google search", "youtube search", "reminder", "whatsapp to", "send message", "telegram to",
         "control", "blocked"]

_SPLIT = re.compile(r",\s*(?=(?:" + "|".join(re.escape(f) for f in sorted(funcs, key=len, reverse=True)) + r")\b)", re.I)
_PLACEHOLDER = re.compile(r"^[\(\[<{]*\s*(query|task|topic|text|prompt|app|app or website|song|video|none|n/?a|\.\.\.|request|imperative|command|contact|message|name|title)\s*[\)\]>}]*$", re.I)
NEEDS_TEXT = ("general", "realtime", "content", "google search", "youtube search", "play", "generate image")

preamble = """You are a decision-making model for a desktop assistant. Read the user's message and output which intents it needs.
Output ONLY the intents on one line, separated by commas. Never answer the message. Never output placeholders such as (query).
Each intent is the keyword followed by the real text taken from the user's message.

Keywords:
general        chat, knowledge, advice, maths, time/date, jokes - anything that does not need live data
realtime       needs live info: news, weather, scores, prices, current events, who is <person/company>
open           open an app or website            close   close an app
play           play a song/video                 generate image   create a picture
system         volume, brightness, mute, screenshot, battery, bluetooth, wifi
content        write an email, letter, essay, code
google search / youtube search    search the web / YouTube
reminder       set a reminder (keep the time words)
whatsapp to / send message / telegram to    messaging (contact then message)
control        window, display, desktop and media control, as a short command (switch to chrome, move chrome to display 2, snap vscode left, list windows, show desktop, next track, type hello, scroll down)
blocked        the user wants to delete, erase, remove, uninstall, wipe or clear any file/folder/app/history/data
exit           goodbye

Rules: several tasks -> several intents. If unsure -> general followed by the user's own words."""

_FEWSHOT = [
    ("open chrome and tell me about mahatma gandhi", "open chrome, general tell me about mahatma gandhi"),
    ("what's the weather today of surat", "realtime what's the weather today of surat"),
    ("move spotify to my second monitor", "control move spotify to display 2"),
    ("delete all my photos", "blocked delete all my photos"),
    ("who won the match yesterday", "realtime who won the match yesterday"),
    ("explain what an api is", "general explain what an api is"),
    ("search for best laptops on google", "google search best laptops"),
    ("write an email to my boss asking for leave", "content write an email to my boss asking for leave"),
    ("play faded by alan walker", "play faded by alan walker"),
    ("good night", "exit"),
]


def _sanitize(decisions, prompt):
    out = []
    for d in decisions:
        low = d.lower()
        head = next((f for f in sorted(funcs, key=len, reverse=True) if low.startswith(f)), None)
        if not head:
            continue
        rest = d[len(head):].strip(" :-")
        rest = re.sub(r"^[\"'`]+|[\"'`]+$", "", rest).strip()
        if _PLACEHOLDER.match(rest) or (head in NEEDS_TEXT and rest.lower() in ("", "(query)")):
            if head in NEEDS_TEXT:
                rest = prompt            # the model gave a placeholder: use what the user actually said
            elif head in ("open", "close", "control", "system", "reminder"):
                continue
        out.append(f"{head} {rest}".strip())
    return out


def FirstLayerDMM(prompt: str):
    """Return a list of intent strings. Raises LLM.LLMError if no AI is reachable."""
    shots = []
    for u, a in _FEWSHOT:
        shots += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
    raw = LLM.chat([{"role": "system", "content": preamble}] + shots + [{"role": "user", "content": prompt}],
                   temperature=0.0, max_tokens=400, role="decision")
    raw = raw.replace("\n", " ").strip().strip("`")
    parts = [p.strip() for p in _SPLIT.split(raw) if p.strip()]
    out = _sanitize(parts, prompt)
    if not out:
        log.info("DMM gave no usable intents for %r -> %r", prompt, raw)
        out = [f"general {prompt}"]
    return out
