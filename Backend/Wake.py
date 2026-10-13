# -*- coding: utf-8 -*-
"""Wake-word helpers (text matching, incomplete-sentence detection, optional Porcupine)."""
import re

from Backend import Config
from Backend.Config import VOICE_DIR, log

_PHONETIC = {"jarvis": ["jarvis", "jarvas", "jervis", "gervis", "jarvice", "jarvus", "service"],
             "null": ["null", "nul", "nol", "knull", "noll"]}
_DANGLING = {"the", "a", "an", "to", "my", "of", "for", "and", "in", "on", "at", "with", "what's", "whats", "is", "are", "from",
             "it", "this", "that", "me", "your", "his", "her", "their", "then", "or", "into", "set", "open", "close", "move",
             "switch", "play", "search", "tell", "what", "how", "who", "where", "when", "can", "could", "please"}


def _variants():
    out = []
    for w in Config.wake_words():
        out += _PHONETIC.get(w, [w])
    # 'service' is only a mis-hearing of jarvis; keep it out unless jarvis is a wake word
    return sorted(set(out), key=len, reverse=True)


def extract_command(heard: str):
    """If `heard` starts with a wake word -> (True, remainder)."""
    h = (heard or "").lower().strip()
    alt = "|".join(re.escape(v) for v in _variants())
    m = re.match(rf"^(?:hey|ok|okay|hi|hello|yo)?[\s,]*(?:{alt})\b[\s,.:!-]*(.*)$", h)
    if not m:
        return False, ""
    return True, m.group(1).strip()


def is_dangling(text: str) -> bool:
    """True if a command looks cut off mid-sentence ("close the", "what's the")."""
    words = re.findall(r"[\w']+", (text or "").lower())
    return bool(words) and (words[-1] in _DANGLING)


class Porcupine:
    """Thin wrapper; fed 512-sample int16 frames by the AudioHub."""

    def __init__(self):
        self.p = None
        self.frame_length = 512

    def start(self) -> bool:
        key = Config.get("PORCUPINE_ACCESS_KEY")
        if not key:
            return False
        try:
            import pvporcupine
            kw = {"keyword_paths": [str(VOICE_DIR / "Jarvis.ppn")]} if (VOICE_DIR / "Jarvis.ppn").exists() else {"keywords": ["jarvis"]}
            self.p = pvporcupine.create(access_key=key, **kw)
            self.frame_length = self.p.frame_length
            return True
        except Exception as e:
            log.info("Porcupine not available (%s) - using speech wake word", e)
            return False

    def process(self, frame) -> bool:
        try:
            return self.p.process(frame) >= 0
        except Exception:
            return False

    def stop(self):
        try:
            if self.p:
                self.p.delete()
        except Exception:
            pass
        self.p = None
