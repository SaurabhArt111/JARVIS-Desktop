# -*- coding: utf-8 -*-
"""First-layer decision model: classifies a request into one or more intents.

Robust against models that echo placeholders (e.g. the literal "(query)") or add commentary.

The router is NOT blind any more: besides the user's message it receives the conversation so far (so "reschedule it" is
understood), what Jarvis can really do, and the live notes / reminders / timers (Backend.Context).
"""
import re

from Backend import LLM
from Backend.Config import log

funcs = ["exit", "general", "realtime", "open", "close", "play", "generate image", "system", "content",
         "google search", "youtube search", "reminder", "whatsapp to", "send message", "telegram to",
         "control", "note", "blocked"]

_SPLIT = re.compile(r",\s*(?=(?:" + "|".join(re.escape(f) for f in sorted(funcs, key=len, reverse=True)) + r")\b)", re.I)
_PLACEHOLDER = re.compile(r"^[\(\[<{]*\s*(query|task|topic|text|prompt|app|app or website|song|video|none|n/?a|\.\.\.|request|imperative|command|contact|message|name|title)\s*[\)\]>}]*$", re.I)
NEEDS_TEXT = ("general", "realtime", "content", "google search", "youtube search", "play", "generate image", "note", "reminder")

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
reminder       ANYTHING about reminders or alarms: set one (keep the time words), list/ask about them, reschedule, change, mark done
note           ANYTHING about the user's notes: write one, read/ask what is in them, edit, add to, turn into a reminder
whatsapp to / send message / telegram to    messaging (contact then message)
control        window, display, desktop and media control, as a short command (switch to chrome, move chrome to display 2, snap vscode left, list windows, show desktop, next track, type hello, scroll down)
blocked        the user wants to delete, erase, remove, uninstall, wipe or clear any file/folder/app/history/data
exit           goodbye

Rules: several tasks -> several intents. If unsure -> general followed by the user's own words.
Questions about the user's OWN reminders, notes or timers ("what's my reminder", "what's on my notes", "do I have any reminders") are
never general or realtime: they are `reminder` / `note` - the assistant has real notes and reminders and answers from them.
Short follow-ups ("reschedule it", "make it 5 am", "the second one", "yes") refer to the conversation shown below: keep the same intent that conversation was about.
"open <site or file> on/in <app or browser>" is ONE open intent: keep the whole phrase (open youtube on brave browser).
THE USER NEVER JUST CHATS ABOUT WHAT HE IS ABOUT TO DO. A statement of what he is going to do with an app, game, site or song - "planning to play GTA V now",
"I'm going to watch YouTube", "let's play minecraft", "I want to listen to faded", "time to open spotify" - is a COMMAND: output open / play for it, never general.
Several apps in one sentence ("open chrome and spotify") are several open intents - one per app, none dropped."""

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
    ("what's on my notes", "note what's on my notes"),
    ("whats my reminder", "reminder whats my reminder"),
    ("reschedule it to 6 pm", "reminder reschedule it to 6 pm"),
    ("remind me to call mom at 5", "reminder remind me to call mom at 5"),
    ("who is iron man and whats my reminder", "realtime who is iron man, reminder whats my reminder"),
    ("make a note buy milk tomorrow at 9 am", "note make a note buy milk tomorrow at 9 am"),
    ("message to rishabh where are you", "send message rishabh where are you"),
    ("open youtube on brave browser", "open youtube on brave browser"),
    ("adjust the volume", "control adjust the volume"),
    ("well planning to play GTA V now", "open gta v"),
    ("i'm going to watch youtube", "open youtube"),
    ("let's play minecraft", "open minecraft"),
    ("i want to listen to faded", "play faded"),
    ("open chrome and spotify", "open chrome, open spotify"),
    ("open notepad, calculator and paint", "open notepad, open calculator, open paint"),
    ("open chrome and play faded", "open chrome, play faded"),
    ("mute the volume and take a screenshot", "system mute the volume, system take a screenshot"),
]


def _sanitize(decisions, prompt):
    out = []
    for d in decisions:
        d = re.sub(r"^(notes|reminders)\b", lambda m: m.group(1)[:-1], d.strip(), flags=re.I)      # "notes what's ..." -> "note what's ..."
        low = d.lower()
        head = next((f for f in sorted(funcs, key=len, reverse=True) if low.startswith(f)), None)
        if not head:                                          # e.g. "open chrome, spotify": keep "spotify" instead of losing it
            if out and out[-1].split()[0] in ("open", "close"):
                out[-1] += f" and {d}"
            elif d:
                out.append(f"general {d}")
            continue
        rest = d[len(head):].strip(" :-")
        rest = re.sub(r"^[\"'`]+|[\"'`]+$", "", rest).strip()
        if _PLACEHOLDER.match(rest) or (head in NEEDS_TEXT and rest.lower() in ("", "(query)")):
            if head in NEEDS_TEXT:
                rest = prompt            # the model gave a placeholder: use what the user actually said
            elif head in ("open", "close", "control", "system"):
                continue
        out.append(f"{head} {rest}".strip())
    return out


def _history_block(history):
    if not history:
        return ""
    lines = []
    for m in history[-6:]:
        who = "User" if m["role"] == "user" else "Jarvis"
        lines.append(f"{who}: {str(m['content'])[:160]}")
    return "\n\nConversation so far (oldest first):\n" + "\n".join(lines)


FORCE_ACTION = """
THIS MESSAGE WAS ALREADY MISHANDLED AS PLAIN CHAT. Assume the user wants something DONE on the computer (open / launch / play / close / set / remind / note ...).
Output ONLY executable intents - never general or realtime. If nothing can be done for this message, output exactly: none"""


def FirstLayerDMM(prompt: str, history=None, world: str = "", force_action: bool = False):
    """Return a list of intent strings. Raises LLM.LLMError if no AI is reachable.
    `history` = Chatbot.recent(); `world` = Context.block(...)  (what Jarvis can do + live notes/reminders/timers)."""
    shots = []
    for u, a in _FEWSHOT:
        shots += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
    system = preamble + (("\n\n" + world) if world else "") + _history_block(history) + (FORCE_ACTION if force_action else "")
    raw = LLM.chat([{"role": "system", "content": system}] + shots + [{"role": "user", "content": prompt}],
                   temperature=0.0, max_tokens=400, role="decision")
    raw = raw.replace("\n", " ").strip().strip("`")
    if force_action and re.match(r"^\W*none\b", raw, re.I):
        return []
    parts = [p.strip() for p in _SPLIT.split(raw) if p.strip()]
    out = _sanitize(parts, prompt)
    if force_action:
        return [d for d in out if not d.lower().startswith(("general", "realtime"))]
    if not out:
        log.info("DMM gave no usable intents for %r -> %r", prompt, raw)
        out = [f"general {prompt}"]
    return out
