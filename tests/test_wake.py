# -*- coding: utf-8 -*-
"""The wake-word stage: engine choice, and OpenWakeWord's frame handling (with a fake model - no audio hardware or model files needed)."""
import sys
import types

import numpy as np
import pytest

from Backend.core import Config
from Backend.voice import Wake


class FakeModel:
    def __init__(self, *a, **kw):
        self.kw, self.calls, self.score = kw, [], 0.0

    def predict(self, audio):
        assert audio.dtype == np.int16 and len(audio) == 1280        # exactly one 80 ms step each time
        self.calls.append(len(audio))
        return {"hey_jarvis_v0.1": self.score}

    def reset(self):
        pass


def fake_models(monkeypatch):
    from Backend.voice import OnnxWake
    monkeypatch.setattr(OnnxWake, "find_models", lambda d=None: {"mel": "m.onnx", "emb": "e.onnx", "hey_jarvis": "h.onnx"})
    monkeypatch.setattr(OnnxWake, "OnnxWakeWord", FakeModel)


@pytest.fixture()
def oww(monkeypatch):
    fake_models(monkeypatch)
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
    fake_models(monkeypatch)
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


def test_without_the_model_files_it_falls_back_quietly(monkeypatch):
    from Backend.voice import OnnxWake
    monkeypatch.setattr(OnnxWake, "find_models", lambda d=None: {})   # "Offline wake word" not downloaded yet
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


# ------------------------------------------------------------------------------------------------ OnnxWake (no openwakeword package)
class _Inp:
    def __init__(self, name, shape):
        self.name, self.shape = name, shape


class _Session:
    """Stands in for onnxruntime.InferenceSession with the real models' shapes."""
    def __init__(self, path, **kw):
        self.path, self.seen = str(path), []

    def get_inputs(self):
        return [_Inp("x", [1, 16, 96])]

    def run(self, _, feeds):
        x = next(iter(feeds.values()))
        self.seen.append(x.shape)
        if "mel" in self.path:                                       # (1, n) audio -> (1, 1, frames, 32)
            return [np.zeros((1, 1, (x.shape[1] - 400) // 160 + 1, 32), dtype=np.float32)]
        if "emb" in self.path:                                       # (b, 76, 32, 1) -> (b, 1, 1, 96)
            assert x.shape[1:] == (76, 32, 1)
            return [np.ones((x.shape[0], 1, 1, 96), dtype=np.float32)]
        assert x.shape == (1, 16, 96)
        return [np.array([[0.8]], dtype=np.float32)]


@pytest.fixture()
def fake_ort(monkeypatch):
    ort = types.ModuleType("onnxruntime")
    ort.SessionOptions = lambda: types.SimpleNamespace()
    ort.InferenceSession = _Session
    monkeypatch.setitem(sys.modules, "onnxruntime", ort)
    return ort


def test_onnx_wake_streams_80ms_steps_with_a_warm_up(fake_ort):
    from Backend.voice import OnnxWake
    w = OnnxWake.OnnxWakeWord("melspectrogram.onnx", "embedding_model.onnx", {"hey_jarvis": "hey_jarvis_v0.1.onnx"}, seed=1)
    scores = [w.predict(np.zeros(1280, dtype=np.int16))["hey_jarvis"] for _ in range(8)]
    assert scores[:5] == [0.0] * 5 and scores[5:] == [pytest.approx(0.8)] * 3      # the first steps are warm-up, as in openwakeword
    assert w.feat.shape[1] == 96 and w.feat.shape[0] <= 120 and w.melbuf.shape[1] == 32
    with pytest.raises(ValueError):
        w.predict(np.zeros(512, dtype=np.int16))


def test_find_models_needs_all_three_files(tmp_path, monkeypatch):
    from Backend.voice import OnnxWake
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda n: None)
    for f in OnnxWake.FILES[:2]:
        (tmp_path / f).write_bytes(b"x")
    assert OnnxWake.find_models(tmp_path) == {}
    (tmp_path / OnnxWake.FILES[2]).write_bytes(b"x")
    assert OnnxWake.find_models(tmp_path)["hey_jarvis"] == tmp_path / OnnxWake.FILES[2]
