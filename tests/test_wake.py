# -*- coding: utf-8 -*-
"""The wake-word stage: engine choice, and OpenWakeWord's frame handling (with a fake model - no audio hardware or model files needed)."""
import sys
import types

import numpy as np
import pytest

from Backend.core import Config
from Backend.voice import Wake


class FakeModel:
    def __init__(self, **kw):
        self.kw, self.calls, self.score = kw, [], 0.0

    def predict(self, audio):
        assert audio.dtype == np.int16 and len(audio) == 1280        # exactly one 80 ms step each time
        self.calls.append(len(audio))
        return {"hey_jarvis_v0.1": self.score}

    def reset(self):
        pass


@pytest.fixture()
def oww(monkeypatch):
    mod = types.ModuleType("openwakeword")
    sub = types.ModuleType("openwakeword.model")
    sub.Model = FakeModel
    mod.model = sub
    monkeypatch.setitem(sys.modules, "openwakeword", mod)
    monkeypatch.setitem(sys.modules, "openwakeword.model", sub)
    Config.save({"WakeEngine": "auto", "WakeSensitivity": "medium", "PORCUPINE_ACCESS_KEY": ""})
    e = Wake.OpenWakeWord()
    assert e.start()
    return e


def frame():
    return (np.random.randn(512) * 500).astype(np.int16)


def test_frames_are_batched_into_80ms_steps(oww):
    for _ in range(5):                                               # 5 x 512 = 2560 samples -> two 1280-sample steps
        oww.process(frame())
    assert oww.m.calls == [1280, 1280]


def test_a_hit_fires_once_per_phrase_and_respects_the_threshold(oww):
    oww.m.score = 0.2
    assert not any(oww.process(frame()) for _ in range(10))          # quiet / other speech: nothing
    oww.m.score = 0.9
    hits = [oww.process(frame()) for _ in range(20)]
    assert sum(hits) == 1                                            # cooldown: the same phrase must not wake Jarvis ten times


@pytest.mark.parametrize("level,thr", [("low", 0.70), ("medium", 0.50), ("high", 0.35)])
def test_sensitivity_setting(monkeypatch, level, thr):
    mod = types.ModuleType("openwakeword"); sub = types.ModuleType("openwakeword.model"); sub.Model = FakeModel; mod.model = sub
    monkeypatch.setitem(sys.modules, "openwakeword", mod); monkeypatch.setitem(sys.modules, "openwakeword.model", sub)
    Config.save({"WakeSensitivity": level})
    e = Wake.OpenWakeWord()
    assert e.start() and e.threshold == thr


def test_engine_choice_prefers_porcupine_then_openwakeword_then_speech(monkeypatch, oww):
    Config.save({"WakeEngine": "auto", "PORCUPINE_ACCESS_KEY": ""})
    eng, name = Wake.make_engine()
    assert name == "openwakeword" and eng is not None                # no Porcupine key -> the free engine
    Config.save({"WakeEngine": "speech"})
    assert Wake.make_engine() == (None, "speech")                    # explicitly the speech fallback
    Config.save({"WakeEngine": "off"})
    assert Wake.make_engine() == (None, "off")
    Config.save({"WakeEngine": "auto"})


def test_without_the_package_it_falls_back_quietly(monkeypatch):
    monkeypatch.setitem(sys.modules, "openwakeword", None)           # import fails
    Config.save({"WakeEngine": "auto", "PORCUPINE_ACCESS_KEY": ""})
    assert Wake.make_engine() == (None, "speech")


def test_porcupine_chosen_but_not_installed_falls_back_to_the_free_engine_and_says_so_once(monkeypatch, oww, caplog):
    import logging
    monkeypatch.setitem(sys.modules, "pvporcupine", None)                          # key set, package missing
    Wake._told.clear()
    Config.save({"WakeEngine": "porcupine", "PORCUPINE_ACCESS_KEY": "abcdefgh12345678"})
    try:
        with caplog.at_level(logging.INFO, logger="jarvis"):
            for _ in range(3):                                                     # the microphone is re-opened by every settings change
                eng, name = Wake.make_engine()
                assert name == "openwakeword" and eng is not None
        msgs = [r.getMessage() for r in caplog.records if "pvporcupine" in r.getMessage()]
        assert len(msgs) == 1 and "pip install pvporcupine" in msgs[0]
    finally:
        Config.save({"WakeEngine": "auto", "PORCUPINE_ACCESS_KEY": ""})
