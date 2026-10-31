# -*- coding: utf-8 -*-
"""Local Whisper (whisper.cpp managed by Jarvis) and the automatic installation of what a feature needs."""
import io
import json
import stat
import sys
import textwrap
import wave
import zipfile

import pytest

from Backend.voice import Audio, WhisperLocal as W
from Backend.addons import Components as C, Features as F
from Backend.core import Config
from Backend.ai import LocalLLM as L
from fakeweb import Site

FAKE_WHISPER = textwrap.dedent('''\
    #!{py}
    import json, os, sys
    from http.server import BaseHTTPRequestHandler, HTTPServer
    a = sys.argv[1:]
    port = int(a[a.index("--port") + 1])
    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "args.json"), "w").write(json.dumps(a))
    class H(BaseHTTPRequestHandler):
        def log_message(self, *x): pass
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
        def do_POST(self):
            n = int(self.headers["Content-Length"]); raw = self.rfile.read(n)
            assert self.path == "/inference" and b"RIFF" in raw and b"WAVE" in raw
            b = json.dumps({{"text": " [BLANK_AUDIO] Open notepad, please.  (silence) "}}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    HTTPServer(("127.0.0.1", port), H).serve_forever()
''')


def _zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in files.items():
            zi = zipfile.ZipInfo(n); zi.external_attr = (stat.S_IFREG | 0o755) << 16
            z.writestr(zi, d)
    return buf.getvalue()


@pytest.fixture()
def web(tmp_path, monkeypatch):
    site = Site()
    monkeypatch.setenv("JARVIS_COMPONENTS", str(tmp_path / "Components"))
    monkeypatch.setenv("JARVIS_GITHUB_API", site.base)
    monkeypatch.setattr(W, "HF", site.base)
    monkeypatch.setattr(W, "HF_MIRROR", site.base)
    monkeypatch.setattr(L, "HF", site.base)
    monkeypatch.setattr(L, "HF_MIRROR", site.base)
    monkeypatch.setattr(L, "_custom_path", lambda: tmp_path / "custom_models.json")
    C._rel_cache.clear(); C.manager.tasks.clear(); L.refresh_components(); L._hw = None
    # the component list is cached per module: rebuild so the patched download hosts apply
    C.manager._factories[:] = [f for f in C.manager._factories if f not in (W._factory, L._factory)] + [W._factory, L._factory]
    L.refresh_components()
    yield site
    W.unload(); L.engine.unload()
    site.close()
    Config.save({"STTEngine": "google", "WakeEngine": "auto", "WhisperModel": "base.en", "LocalSmartModel": "", "LocalAI": "On", "LocalSetup": "", "LocalGPU": "auto"})


def _publish_whisper(site, server=True):
    exe = FAKE_WHISPER.format(py=sys.executable).encode()
    name = "whisper-bin-x64.zip" if W.IS_WIN else "whisper-bin-linux-x64.zip"
    site.add("/dl/" + name, _zip({"Release/whisper-server": exe} if server else {"Release/whisper-cli": b"#!/bin/sh\necho ' hello world [BLANK_AUDIO]'\n"}))
    site.json["/repos/ggml-org/whisper.cpp/releases/latest"] = {"tag_name": "v1.8.0", "assets": [{"name": name, "browser_download_url": site.base + "/dl/" + name}]}
    site.add("/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin", b"ggml" + bytes(20000))


def _pcm(seconds=1):
    return bytes(2 * 16000 * seconds)


def test_release_asset_choice_for_whisper_cpp():
    names = ["whisper-bin-Win32.zip", "whisper-bin-x64.zip", "whisper-blas-bin-x64.zip", "whisper-cublas-12.4.0-bin-x64.zip", "whisper-cublas-11.8.0-bin-x64.zip",
             "whispercpp.jar", "whisper-v1.8.0-xcframework.zip"]
    assert W.pick_asset(names, "win") == ["whisper-bin-x64.zip"]
    assert W.pick_asset(["whisper-bin-linux-x64.tar.gz", "whisper-bin-Win32.zip"], "linux") == ["whisper-bin-linux-x64.tar.gz"]
    assert W.pick_asset(["nothing.zip"], "win") == []


def test_wav_and_noise_cleanup():
    w = wave.open(io.BytesIO(W.wav_bytes(_pcm(), 16000)))
    assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 16000, 16000)
    assert W.clean_text(" [BLANK_AUDIO]  (silence) Hello  there [Music] ") == "Hello there"
    assert W.clean_text("[BLANK_AUDIO]") == ""


def test_turning_whisper_on_downloads_and_configures_everything(web):
    _publish_whisper(web)
    assert not W.ready()
    before = dict(Config.load())
    Config.save({"STTEngine": "whisper"})
    assert F.on_settings_changed(before, dict(Config.load())) == ["whisper"]
    for cid in W.required_ids():
        for _ in range(100):
            t = C.manager.tasks.get(cid)
            if t and t.state in ("done", "error"):
                break
            import time; time.sleep(0.1)
        assert C.manager.tasks[cid].state == "done", C.manager.tasks[cid].error
    assert W.ready() and F.status(F.get("whisper"))["state"] == "ready"
    # a second save with the feature already on does not download again
    assert F.on_settings_changed(dict(Config.load()), dict(Config.load())) == []


def test_ready_event_and_microphone_reload_after_the_download(web):
    _publish_whisper(web)
    events, reloaded = [], []
    F.listeners.append(lambda fid, ev, text: events.append((fid, ev)))
    F.hooks["audio"] = lambda: reloaded.append(1)
    try:
        ok, msg = F.enable("whisper", wait=True)
        import time; time.sleep(0.3)
        assert ok and ("whisper", "ready") in events and reloaded
    finally:
        F.listeners.clear(); F.hooks["audio"] = None


def test_transcribe_through_the_managed_whisper_server(web):
    _publish_whisper(web)
    F.enable("whisper", wait=True)
    Config.save({"STTEngine": "whisper"})
    assert W.transcribe(_pcm()) == "Open notepad, please."
    assert Audio.transcribe(_pcm()) == "Open notepad, please."                                  # the normal entry point uses it
    args = json.loads((C.manager.get(W.ENGINE_ID).exe().parent / "args.json").read_text())
    assert args[args.index("--host") + 1] == "127.0.0.1" and "-m" in args
    W.unload()


def test_command_line_whisper_is_the_fallback_when_there_is_no_server(web):
    _publish_whisper(web, server=False)
    F.enable("whisper", wait=True)
    assert W.transcribe(_pcm()) == "hello world"


def test_whisper_not_installed_falls_back_quietly(web, monkeypatch):
    Config.save({"STTEngine": "whisper"})
    called = []
    monkeypatch.setitem(sys.modules, "speech_recognition", type(sys)("speech_recognition"))
    sr = sys.modules["speech_recognition"]

    class Rec:
        def recognize_google(self, audio, language=None):
            called.append(language); return "from google"
    sr.Recognizer, sr.AudioData = Rec, lambda *a: object()
    sr.UnknownValueError = sr.RequestError = Exception
    assert Audio.transcribe(_pcm()) == "from google" and called


def test_removing_the_model_turns_the_feature_into_needs_download_not_a_crash(web):
    _publish_whisper(web)
    F.enable("whisper", wait=True)
    C.manager.remove(W.BY_NAME["base.en"].id)
    st = F.status(F.get("whisper"))
    assert st["enabled"] and not st["ready"] and st["state"] == "needs download" and st["missing"] == [W.BY_NAME["base.en"].id]
    assert F.on_settings_changed(dict(Config.load()), dict(Config.load())) == []                  # never silently re-downloads what the user removed


def test_a_failed_download_is_reported_with_its_reason(web):
    events = []
    F.listeners.append(lambda fid, ev, text: events.append((fid, ev, text)))
    try:
        F.enable("whisper", wait=True)                                                             # nothing published: the servers answer 404
        import time; time.sleep(0.3)
    finally:
        F.listeners.clear()
    assert any(e[1] == "failed" for e in events)
    assert F.status(F.get("whisper"))["state"] == "error" and F.status(F.get("whisper"))["error"]


def test_porcupine_needs_a_key_first(web):
    ok, msg = F.enable("porcupine")
    assert not ok and "access key" in msg and Config.get("WakeEngine", "auto") != "porcupine"


def test_wake_feature_downloads_its_three_small_models_instead_of_a_python_package(web):
    from Backend.voice import OnnxWake
    comp = C.manager.get(F.WAKE_ID)
    assert comp is not None and isinstance(comp, C.FilesComponent) and C.manager.get("pip:openwakeword") is None
    assert [n for _, n in comp.files] == list(OnnxWake.FILES) and all(u.startswith(OnnxWake.RELEASE) for u, _ in comp.files)
    assert F.WAKE_ID in F.get("wake").components()


def test_a_files_component_is_installed_only_when_every_file_arrived(web):
    web.add("/w/a.onnx", b"A" * 100); web.add("/w/b.onnx", b"B" * 50)
    comp = C.FilesComponent(id="test:files", title="Test files", group="Voice", kind="model", size_mb=1,
                            files=[(web.base + "/w/a.onnx", "a.onnx"), (web.base + "/w/b.onnx", "b.onnx")])
    C.manager.register(comp)
    assert not comp.installed()
    t = C.manager.install("test:files", wait=True)
    assert t.state == "done" and comp.installed() and (comp.dir() / "b.onnx").read_bytes() == b"B" * 50
    (comp.dir() / "a.onnx").unlink()
    assert not comp.installed()


def test_local_ai_feature_and_first_run_offer(web):
    plan = F.first_run_plan()
    assert plan["ids"][0].startswith("engine:llama:") and plan["ids"][1] == "model:qwen2.5-0.5b" and plan["size_mb"] > 0
    assert F.first_run_needed()
    F.skip_first_run()
    assert not F.first_run_needed()
    Config.save({"LocalSetup": ""})
    assert F.first_run_needed()


def test_smart_feature_picks_the_model_recommended_for_this_pc(web, monkeypatch):
    monkeypatch.setattr(L, "hardware", lambda refresh=False: L.Hardware(ram_gb=16))
    f = F.get("smart_ai")
    assert not f.enabled() and "model:qwen2.5-3b" in f.components()
    monkeypatch.setattr(L, "hardware", lambda refresh=False: L.Hardware(ram_gb=3))
    ok, msg = F.enable("smart_ai")
    assert not ok and "too little memory" in msg


# ------------------------------------------------------------------------------------------------ automatic setup
def test_first_start_downloads_jarvis_ai_by_itself_once(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_COMPONENTS", str(tmp_path / "Components"))
    L.refresh_components()
    started = []
    monkeypatch.setattr(C.manager, "ensure", lambda ids, wait=False: started.append(list(ids)) or ["task"])
    Config.save({"LocalSetup": "", "LocalAI": "On", "LocalAutoSetup": "On", "LocalGPU": "auto"})
    assert F.auto_setup() == ["task"]
    assert started == [["engine:llama:cpu", "model:" + L.DEFAULT_FAST]]               # the small processor engine + the Quick model
    assert F.auto_setup() == [] and len(started) == 1                                  # only ever once - removing it later keeps it removed
    Config.save({"LocalSetup": "", "LocalAutoSetup": "Off"})
    assert F.auto_setup() == []
    Config.save({"LocalSetup": "done", "LocalAutoSetup": "On"})


def test_the_quick_model_follows_a_freshly_installed_engine(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_COMPONENTS", str(tmp_path / "Components"))
    L.refresh_components()
    got = []
    monkeypatch.setattr(C.manager, "install", lambda cid, wait=False: got.append(cid))
    Config.save({"LocalAI": "On"})
    F._listener(C.Task("engine:llama:vulkan", state="done"))
    assert got == ["model:" + L.DEFAULT_FAST]
    F._listener(C.Task("engine:llama:vulkan", state="error"))                          # a failed engine fetches nothing more
    assert len(got) == 1
    monkeypatch.setattr(L, "installed_models", lambda: [L.BY_ID[L.DEFAULT_FAST]])
    F._listener(C.Task("engine:llama:cpu", state="done"))                              # a model is already there: nothing to do
    assert len(got) == 1
