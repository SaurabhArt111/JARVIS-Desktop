# -*- coding: utf-8 -*-
"""Natural conversation: interrupting Jarvis while it speaks (barge-in) and the follow-up listening window. A fake microphone plays scripted
audio: room noise, Jarvis' own voice coming back through the speakers (echo), and the user talking over it."""
import collections
import threading
import time

import numpy as np
import pytest

from Backend.core import Config
from Backend.voice import Audio

FRAME = Audio.FRAME


def tone(level, frames):
    """`frames` frames of a tone whose RMS is `level` (0..1 of full scale)."""
    t = np.arange(FRAME * frames)
    amp = level * np.sqrt(2) * 32767
    return [f.astype(np.int16) for f in np.split((amp * np.sin(t * 0.3)).astype(np.int16), frames)]


class FakeMic:
    name = "fake mic"

    def __init__(self):
        self.q = collections.deque()
        self.noise = 0.002

    def feed(self, frames):
        self.q.extend(frames)

    def read(self):
        if self.q:
            return self.q.popleft()
        time.sleep(0.0005)
        return tone(self.noise, 1)[0]

    def close(self):
        pass


@pytest.fixture()
def hub(monkeypatch):
    monkeypatch.setattr(Audio, "make_engine", lambda: (None, "speech"))
    Config.save({"BargeIn": "On", "WakeEngine": "auto", "MicEnabled": "On"})
    mic = FakeMic()
    ev = {"cmd": [], "barge": [], "nospeech": [], "heard": []}
    said = {"text": "what about tomorrow"}

    def stt(pcm):
        ev["heard"].append(len(pcm))
        return said["text"]
    h = Audio.AudioHub(on_state=lambda s, d: None, on_level=lambda v: None, on_command=lambda t, s: ev["cmd"].append((t, s)),
                       on_nospeech=lambda: ev["nospeech"].append(1), source_factory=lambda: mic, stt=stt, on_barge=lambda: ev["barge"].append(1))
    h.start()
    time.sleep(0.05)
    mic.feed(tone(0.002, 30))                         # room noise: the hub learns the noise floor
    wait(lambda: not mic.q)
    h.mic, h.ev, h.said = mic, ev, said
    yield h
    h.stop()
    time.sleep(0.05)


def wait(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_talking_over_jarvis_stops_it_and_the_words_become_the_next_request(hub):
    hub.set_speaking(True, "Here is the weather for today, sunny with a light breeze.")
    hub.mic.feed(tone(0.02, 15))                     # Jarvis' own voice in the mic (echo) - learnt as the level to beat
    hub.mic.feed(tone(0.03, 20))                     # it gets a little louder: still Jarvis, no interruption
    assert wait(lambda: not hub.mic.q) and not hub.ev["barge"]
    hub.mic.feed(tone(0.2, 35))                      # the user speaks clearly louder than the echo
    hub.mic.feed(tone(0.002, 40))                    # ... and stops
    assert wait(lambda: hub.ev["barge"]), "barge-in was not detected"
    assert wait(lambda: hub.ev["cmd"]), "the interruption was not captured as a request"
    assert hub.ev["cmd"][0] == ("what about tomorrow", "voice")
    assert len(hub.ev["barge"]) == 1                 # once per answer


def test_its_own_voice_is_never_taken_for_a_command(hub):
    hub.said["text"] = "the weather for today sunny"   # what the recogniser "heard" is just Jarvis' sentence
    hub.set_speaking(True, "Here is the weather for today, sunny with a light breeze.")
    hub.mic.feed(tone(0.01, 15))
    hub.mic.feed(tone(0.2, 35) + tone(0.002, 40))
    assert wait(lambda: hub.ev["barge"])
    assert wait(lambda: hub.ev["heard"])
    time.sleep(0.2)
    assert hub.ev["cmd"] == []


def test_barge_in_can_be_switched_off(hub):
    Config.save({"BargeIn": "Off"})
    hub.set_speaking(True, "Hello there.")
    hub.mic.feed(tone(0.01, 15) + tone(0.2, 35) + tone(0.002, 40))
    assert wait(lambda: not hub.mic.q)
    time.sleep(0.2)
    assert hub.ev["barge"] == [] and hub.ev["cmd"] == []
    Config.save({"BargeIn": "On"})


def test_follow_up_window_closes_quietly_when_nothing_is_said(hub):
    hub.set_speaking(False)
    hub.arm_command(0.3, quiet=True)
    hub.mic.feed(tone(0.002, 40))
    assert wait(lambda: hub.state == Audio.STANDBY)
    time.sleep(0.1)
    assert hub.ev["nospeech"] == []                   # no "I didn't catch that" after a normal answer
    hub.arm_command(0.3)                              # a real listen (button / wake word) still says so
    hub.mic.feed(tone(0.002, 40))
    assert wait(lambda: hub.ev["nospeech"])


def test_follow_up_carries_on_the_conversation(hub):
    hub.arm_command(3.0, quiet=True)
    hub.mic.feed(tone(0.002, 5) + tone(0.15, 30) + tone(0.002, 40))
    assert wait(lambda: hub.ev["cmd"])
    assert hub.ev["cmd"][0] == ("what about tomorrow", "voice")


@pytest.mark.parametrize("heard,spoken,echo", [
    ("the weather for today", "Here is the weather for today, sunny.", True),
    ("stop", "Here is the weather for today, sunny.", False),               # one word: always the user
    ("what about tomorrow", "Here is the weather for today, sunny.", False),
    ("", "anything", True),
])
def test_echo_recognition(heard, spoken, echo):
    assert Audio.is_echo(heard, spoken) is echo
