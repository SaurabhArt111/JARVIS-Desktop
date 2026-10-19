# -*- coding: utf-8 -*-
import time

import pytest
import requests

from Backend import Config, ImageGeneration as IG


class Resp:
    def __init__(self, status=200, content=b"\x89PNG\r\n\x1a\nfake", ctype="image/png", js=None):
        self.status_code, self.content, self.headers, self._js, self.text = status, content, {"content-type": ctype}, js or {}, ""

    def json(self):
        return self._js


def wait(job, t=5):
    end = time.time() + t
    while job.status in ("queued", "working") and time.time() < end:
        time.sleep(0.02)
    return job


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    Config.save({"HuggingFaceAPIKey": "", "ImageProvider": "auto", "ImageQuality": "best", "ImageModel": "", "ImageCount": "1", "ImageSize": "1024", "PollinationsAPIKey": ""})
    events = []
    IG.listeners.append(events.append)
    yield events
    IG.listeners.remove(events.append)


def test_works_without_any_key_through_pollinations(monkeypatch, clean):
    seen = []
    monkeypatch.setattr(requests, "get", lambda url, **k: (seen.append(url), Resp())[1])
    j = wait(IG.start("a red fox in the snow", style="photo"))
    assert j.status == "done" and len(j.paths) == 1 and j.provider == "Pollinations"
    assert "pollinations.ai/prompt/" in seen[0] and "red%20fox" in seen[0] and "photorealistic" in requests.utils.unquote(seen[0])
    assert [e["type"] for e in clean][0] == "image_start" and clean[-1]["type"] == "image_done"


def test_huggingface_ladder_falls_through_on_credit_and_rate_errors(monkeypatch, clean):
    Config.save({"HuggingFaceAPIKey": "hf_test"})
    tried = []

    def fake(model, prompt, w, h, seed):
        tried.append(model)
        if model.startswith("Qwen"):
            raise IG._Skip("credits")
        if "FLUX.1-dev" in model:
            raise IG._Skip("rate")
        return b"\xff\xd8\xff-jpeg"
    monkeypatch.setattr(IG, "_hf_client_generate", fake)
    monkeypatch.setitem(__import__("sys").modules, "huggingface_hub", type("M", (), {})())
    j = wait(IG.start("a castle"))
    assert j.status == "done" and tried == ["Qwen/Qwen-Image-2512", "black-forest-labs/FLUX.1-dev", "Tongyi-MAI/Z-Image-Turbo"]
    assert j.paths[0].endswith(".jpg") and j.provider == "Hugging Face"


def test_everything_down_gives_a_clear_error(monkeypatch, clean):
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp(status=429, ctype="text/plain", js={"error": "slow down"}))
    j = wait(IG.start("x"))
    assert j.status == "error" and "rate limiting" in j.error and clean[-1]["type"] == "image_error"


def test_bad_key_stops_the_ladder_and_uses_the_free_provider(monkeypatch, clean):
    Config.save({"HuggingFaceAPIKey": "hf_bad"})
    tried = []

    def fake(model, *a):
        tried.append(model)
        raise IG._Skip("rejected", fatal=True)
    monkeypatch.setattr(IG, "_hf_client_generate", fake)
    monkeypatch.setitem(__import__("sys").modules, "huggingface_hub", type("M", (), {})())
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())
    j = wait(IG.start("x"))
    assert len(tried) == 1 and j.status == "done" and j.provider == "Pollinations"


def test_several_variations_and_shapes(monkeypatch, clean):
    sizes = []
    monkeypatch.setattr(requests, "get", lambda url, **k: (sizes.append(url), Resp())[1])
    j = wait(IG.start("a lake", n=3, aspect="wide"))
    assert len(j.paths) == 3 and len(set(j.paths)) == 3 and "width=1024&height=576" in sizes[0]
    assert sum(1 for e in clean if e["type"] == "image_partial") == 3


def test_forced_model_and_quality_ladders():
    Config.save({"ImageModel": "my/model"})
    assert IG.ladder() == ["my/model"]
    Config.save({"ImageModel": "", "ImageQuality": "fast"})
    assert IG.ladder()[0].endswith("FLUX.1-schnell")
    Config.save({"ImageQuality": "best"})
    assert IG.ladder()[0] == "Qwen/Qwen-Image-2512"
