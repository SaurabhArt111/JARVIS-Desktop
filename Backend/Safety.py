# -*- coding: utf-8 -*-
"""Safety layer: this assistant can NOT delete anything.

Two independent guards:
 1. `is_delete_request(text)`  - catches user requests (typed or spoken).
 2. `is_blocked_command(cmd)`  - catches anything an LLM decision might emit.
In addition, no code path in this project deletes user files, folders,
applications, history or data. Existing files are never overwritten either
(new files get a timestamp suffix).
"""
import re

REFUSALS = [
    "I'm not able to delete anything. That capability is deliberately switched off.",
    "Deleting isn't something I can do. I can open, move or organise things, but never remove them.",
    "I don't have permission to delete or erase anything, so I'll leave that one for you to do manually.",
]

_HARD = r"(delete|erase|wipe|shred|destroy|uninstall|rmdir|purge|trash|obliterate|annihilate|format\s+(?:the\s+)?(?:drive|disk|disc|usb|partition)|rm\s+-?r?f?|del\s+/|remove-item|empty\s+(?:the\s+)?(?:recycle\s*bin|trash|bin))"
_SOFT_VERB = r"(remove|clear|get\s+rid\s+of|throw\s+away|discard|drop)"
_SOFT_OBJ = (r"(file|files|folder|folders|directory|document|documents|photo|photos|picture|pictures|"
             r"image|images|video|videos|app|apps|application|program|software|history|log|logs|chat|"
             r"chats|data|cache|recycle|bin|download|downloads|everything|all|memory|notes?|reminders?|"
             r"conversation|messages?|it|them|that|this)")

_HARD_RE = re.compile(rf"\b{_HARD}\b", re.I)
_SOFT_RE = re.compile(rf"\b{_SOFT_VERB}\b(?:\s+\w+){{0,3}}?\s+\b{_SOFT_OBJ}\b", re.I)
# benign phrases that merely contain a soft verb
_ALLOW = re.compile(r"\b(remove|clear)\s+(?:the\s+)?(?:background\s+noise|noise|distractions?|focus|filter)\b", re.I)


def is_delete_request(text: str) -> bool:
    if not text:
        return False
    t = text.strip()
    if _HARD_RE.search(t):
        return True
    if _ALLOW.search(t):
        return False
    return bool(_SOFT_RE.search(t))


def is_blocked_command(cmd: str) -> bool:
    """Used on LLM-produced decisions before they are executed."""
    c = (cmd or "").strip().lower()
    if c.startswith("blocked"):
        return True
    return is_delete_request(c)


def refusal(seed: str = "") -> str:
    return REFUSALS[sum(map(ord, seed)) % len(REFUSALS)] if seed else REFUSALS[0]
