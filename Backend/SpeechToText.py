# -*- coding: utf-8 -*-
"""Speech to text with live microphone levels (for the waveform) and clear errors."""
import threading
import time

import numpy as np

from Backend import Config
from Backend.Config import log


class MicError(Exception):
    pass


def microphones():
    try:
        import speech_recognition as sr
        return sr.Microphone.list_microphone_names()
    except Exception:
        return []


class _LevelStream:
    """Proxy around the mic stream that reports RMS levels while audio is read."""

    def __init__(self, stream, on_level):
        self._s, self._cb = stream, on_level

    def read(self, size):
        data = self._s.read(size)
        try:
            a = np.frombuffer(data, dtype=np.int16).astype(np.float32)
            if a.size:
                rms = float(np.sqrt(np.mean(a * a))) / 32768.0
                self._cb(min(1.0, rms * 6))
        except Exception:
            pass
        return data

    def __getattr__(self, k):
        return getattr(self._s, k)


def _translate(text):
    try:
        import mtranslate as mt
        return mt.translate(text, "en", "auto")
    except Exception as e:
        log.info("translation failed: %s", e)
        return text


def listen_once(on_level=lambda v: None, cancel: threading.Event = None, timeout=7, phrase_limit=12):
    """Listen for one phrase. Returns text ('' if nothing understood).
    Raises MicError with a user-friendly message when the microphone/network is unusable."""
    try:
        import speech_recognition as sr
    except Exception:
        raise MicError("Voice input needs the SpeechRecognition package. Run: pip install SpeechRecognition PyAudio")
    rec = sr.Recognizer()
    rec.dynamic_energy_threshold = True
    rec.pause_threshold = 0.8
    try:
        mic = sr.Microphone()
    except Exception:
        raise MicError("I can't find a microphone. Plug one in or check your privacy settings.")
    try:
        with mic as source:
            source.stream = _LevelStream(source.stream, on_level)
            rec.adjust_for_ambient_noise(source, duration=0.4)
            deadline = time.time() + timeout
            audio = None
            while time.time() < deadline:
                if cancel is not None and cancel.is_set():
                    return ""
                try:
                    audio = rec.listen(source, timeout=1.0, phrase_time_limit=phrase_limit)
                    break
                except sr.WaitTimeoutError:
                    continue
            if audio is None:
                return ""
    except OSError as e:
        raise MicError(f"The microphone is busy or unavailable ({e.__class__.__name__}).")
    on_level(0.0)
    lang = Config.get("InputLanguage", "en")
    try:
        text = rec.recognize_google(audio, language=lang)
    except sr.UnknownValueError:
        return ""
    except sr.RequestError:
        raise MicError("Speech recognition needs an internet connection right now.")
    if lang.lower() not in ("en", "en-us", "en-gb", "en-in"):
        text = _translate(text)
    return text.strip()
