# -*- coding: utf-8 -*-
"""Voice quality: where the wake word may be, the offline speech fallback, the phrase cache of the speaking voice."""
import asyncio
import sys
import types

import pytest

from Backend.core import Config
from Backend.voice import Audio, TextToSpeech as T
from Backend.voice.Wake import extract_command


@pytest.mark.parametrize("heard,hit,rest", [
    ("jarvis open chrome", True, "open chrome"),
    ("hey jarvis, open chrome", True, "open chrome"),
    ("okay so jarvis open chrome", True, "open chrome"),       # a few words in
    ("open chrome, jarvis", True, "open chrome"),               # at the end
    ("jervis what time is it", True, "what time is it"),        # misheard
    ("open chrome jarvus", True, "open chrome"),
    ("jarvis", True, ""),
    ("tell me about jarvis the movie", False, ""),              # mentioned, not addressed
    ("the service is down", False, ""),
    ("what is a null pointer", False, ""),
])
def test_wake_word_positions(heard, hit, rest):
    Config.save({"WakeWords": "jarvis,null"})
    assert extract_command(heard) == (hit, rest)


def test_google_unreachable_falls_back_to_offline_whisper(monkeypatch):
    class RequestError(Exception):
        pass

    class UnknownValueError(Exception):
        pass

    class Rec:
        def recognize_google(self, *a, **k):
            raise RequestError("no internet")
    fake = types.SimpleNamespace(Recognizer=Rec, AudioData=lambda *a: None, RequestError=RequestError, UnknownValueError=UnknownValueError)
    monkeypatch.setitem(sys.modules, "speech_recognition", fake)
    from Backend.voice import WhisperLocal
    Config.save({"STTEngine": "google"})
    monkeypatch.setattr(WhisperLocal, "ready", lambda: True)
    monkeypatch.setattr(WhisperLocal, "transcribe", lambda pcm, rate=16000: "open notepad")
    assert Audio.transcribe(b"\0" * 3200) == "open notepad"
    monkeypatch.setattr(WhisperLocal, "ready", lambda: False)
    with pytest.raises(ConnectionError):
        Audio.transcribe(b"\0" * 3200)


def test_short_phrases_are_cached_and_reused_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_cache_path", lambda text: tmp_path / "cache" / (str(abs(hash(text))) + ".mp3"))
    calls = []

    async def synth_once(text, path):
        calls.append(text)
        path.write_bytes(b"ID3" + b"0" * 2000)
    monkeypatch.setattr(T, "_synth_once", synth_once)
    out = tmp_path / "part.mp3"
    asyncio.run(T._synth("Good morning, sir.", out))
    asyncio.run(T._synth("Good morning, sir.", out))
    assert calls == ["Good morning, sir."] and out.stat().st_size > 1000          # second time: from the cache, no network

    async def offline(text, path):
        raise OSError("no internet")
    monkeypatch.setattr(T, "_synth_once", offline)
    asyncio.run(T._synth("Good morning, sir.", out))                               # still works offline
    with pytest.raises(OSError):
        asyncio.run(T._synth("Something never said before.", out))


def test_a_dropped_connection_is_retried_once(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_cache_path", lambda text: tmp_path / "c.mp3")
    n = []

    async def flaky(text, path):
        n.append(1)
        if len(n) == 1:
            raise ConnectionResetError()
        path.write_bytes(b"0" * 2000)
    monkeypatch.setattr(T, "_synth_once", flaky)
    asyncio.run(T._synth("hello", tmp_path / "o.mp3"))
    assert len(n) == 2


def test_greeting_is_spoken_at_login_unless_turned_off(monkeypatch):
    from PyQt5.QtCore import QCoreApplication
    from Backend.core.Engine import Engine
    from Backend.ai import LLM
    QCoreApplication.instance() or QCoreApplication([])
    monkeypatch.setattr(T, "warmup", lambda *a, **k: None)
    spoken = []
    monkeypatch.setattr(T, "speak", lambda text, **k: spoken.append(text) or True)
    monkeypatch.setattr(LLM, "online", lambda force=False: True)
    e = Engine()
    try:
        e.greet(speak=True, wait_for_network=True)
        import time
        end = time.time() + 3
        while not spoken and time.time() < end:
            time.sleep(0.02)
        assert spoken                                                              # (main.py decides `speak` from SpeakGreeting + GreetAtLogin)
    finally:
        e.shutdown()
