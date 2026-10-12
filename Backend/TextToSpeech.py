# -*- coding: utf-8 -*-
"""Text to speech (edge-tts neural voices, pyttsx3 offline fallback) with barge-in stop()."""
import asyncio
import re
import threading

from Backend import Config
from Backend.Config import DATA_DIR, log

SPEECH_FILE = DATA_DIR / "speech.mp3"
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]+")
_stop = threading.Event()
_speaking = threading.Event()
_lock = threading.Lock()

POINTERS = ["The rest of the answer is on your screen.", "You'll find the full answer in the chat.",
            "I've put the details on screen for you."]


def clean_for_speech(text: str) -> str:
    text = _EMOJI.sub("", str(text))
    text = re.sub(r"```.*?```", " code omitted. ", text, flags=re.S)
    text = re.sub(r"https?://\S+", "link", text)
    return re.sub(r"\s+", " ", text).strip()


def shorten(text: str) -> str:
    sents = re.split(r"(?<=[.!?])\s+", text)
    if len(sents) > 6 or len(text) > 600:
        return " ".join(sents[:3]) + " " + POINTERS[len(text) % len(POINTERS)]
    return text


def is_speaking() -> bool:
    return _speaking.is_set()


def stop():
    _stop.set()
    try:
        import pygame
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
    except Exception:
        pass


async def _synth(text):
    import edge_tts
    com = edge_tts.Communicate(text, Config.get("AssistantVoice", "en-GB-RyanNeural"), rate="+8%")
    await asyncio.wait_for(com.save(str(SPEECH_FILE)), timeout=25)


def _play_file():
    import pygame
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    pygame.mixer.music.load(str(SPEECH_FILE))
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        if _stop.is_set():
            pygame.mixer.music.stop()
            break
        pygame.time.wait(40)
    try:
        pygame.mixer.music.unload()    # release the file handle
    except Exception:
        pass


def _fallback(text):
    import pyttsx3
    eng = pyttsx3.init()
    eng.say(text)
    eng.runAndWait()


def speak(text: str, on_start=lambda: None, on_end=lambda: None) -> bool:
    """Blocking. Returns True if audio was played. Never raises."""
    text = shorten(clean_for_speech(text))
    if not text:
        return False
    with _lock:
        _stop.clear()
        _speaking.set()
        try:
            on_start()
            try:
                asyncio.run(_synth(text))
                _play_file()
                return True
            except Exception as e:
                log.info("edge-tts path failed (%s); trying offline voice", e)
                try:
                    _fallback(text)
                    return True
                except Exception as e2:
                    log.info("offline voice failed: %s", e2)
                    return False
        finally:
            _speaking.clear()
            on_end()
