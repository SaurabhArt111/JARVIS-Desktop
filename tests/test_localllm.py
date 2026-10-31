# -*- coding: utf-8 -*-
"""The built-in local AI: model catalog, hardware choices, engine download, starting / stopping the engine, routing. Everything runs against a
fake release server and a fake `llama-server` program, so no real download or model is needed."""
import io
import json
import os
import stat
import sys
import textwrap
import time
import zipfile

import pytest

from Backend.addons import Components as C
from Backend.core import Config
from Backend.ai import LLM, LocalLLM as L, Runner
from fakeweb import Site

FAKE_SERVER = textwrap.dedent('''\
    #!{py}
    import json, os, sys
    from http.server import BaseHTTPRequestHandler, HTTPServer
    a = sys.argv[1:]
    def opt(n, d=None):
        return a[a.index(n) + 1] if n in a else d
    if "--version" in a:
        print("version: 9000"); sys.exit(0)
    if os.environ.get("FAKE_REJECT_JINJA") and "--jinja" in a:
        sys.stderr.write("error: invalid argument: --jinja\\n"); sys.exit(2)
    if os.environ.get("FAKE_CRASH"):
        sys.stderr.write("ggml_vulkan: no device found\\n"); sys.exit(3)
    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "args.json"), "w").write(json.dumps(a))
    class H(BaseHTTPRequestHandler):
        def log_message(self, *x): pass
        def _send(self, code, obj):
            b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            self._send(200, {{"status": "ok"}})
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            last = [m for m in body["messages"] if m["role"] == "user"][-1]["content"]
            msg = {{"role": "assistant", "content": "echo: " + last}}
            if body.get("response_format"):
                open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.json"), "w").write(json.dumps(body["response_format"]))
                want = {{"kind": "command", "calls": [{{"tool": "open", "args": {{"target": "chrome"}}}}]}} if "crome" in last else {{"kind": "chat", "calls": []}}
                msg = {{"role": "assistant", "content": json.dumps(want)}}
            if body.get("tools") and "open" in last.lower():
                msg = {{"role": "assistant", "content": "", "tool_calls": [{{"id": "c1", "type": "function", "function": {{"name": "open_app", "arguments": json.dumps({{"name": "notepad"}})}}}}]}}
            self._send(200, {{"choices": [{{"message": msg}}]}})
    HTTPServer(("127.0.0.1", int(opt("--port"))), H).serve_forever()
''')


def _zip(files: dict, mode=0o755) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in files.items():
            zi = zipfile.ZipInfo(n)
            zi.external_attr = (stat.S_IFREG | mode) << 16
            z.writestr(zi, d)
    return buf.getvalue()


@pytest.fixture()
def web(tmp_path, monkeypatch):
    site = Site()
    monkeypatch.setenv("JARVIS_COMPONENTS", str(tmp_path / "Components"))
    monkeypatch.setenv("JARVIS_GITHUB_API", site.base)
    monkeypatch.setattr(L, "HF", site.base)
    monkeypatch.setattr(L, "HF_MIRROR", site.base)
    monkeypatch.setattr(L, "_custom_path", lambda: tmp_path / "custom_models.json")
    C._rel_cache.clear()
    C.manager.tasks.clear()
    L.refresh_components()
    L.engine.unload()
    L._hw = None
    yield site
    L.engine.unload()
    site.close()
    L.refresh_components()
    Config.save({k: v for k, v in {"AIMode": "auto", "LocalGPU": "auto", "LocalFastModel": "", "LocalSmartModel": "", "LocalAI": "On", "LocalKeepAliveMin": "10"}.items()})


def _publish_engine(site, with_cuda=False):
    exe = FAKE_SERVER.format(py=sys.executable).encode()
    names = {"llama-b9000-bin-ubuntu-x64.zip": {"build/bin/llama-server": exe}}
    for n, files in names.items():
        site.add("/dl/" + n, _zip(files))
    site.json["/repos/ggml-org/llama.cpp/releases/latest"] = {
        "tag_name": "b9000", "assets": [{"name": n, "browser_download_url": site.base + "/dl/" + n} for n in names]}


def _publish_model(site, mid="qwen2.5-0.5b", size=200_000):
    m = L.BY_ID[mid]
    site.add(f"/{m.repo}/resolve/main/{m.file}", os.urandom(size))


def _install(*ids):
    for cid in ids:
        t = C.manager.install(cid, wait=True)
        assert t.state == "done", (cid, t.error)


@pytest.fixture()
def ready(web, monkeypatch):
    """Engine + the default fast model installed from the fake servers."""
    monkeypatch.setattr(L, "IS_WIN", False)
    _publish_engine(web)
    _publish_model(web)
    _install("engine:llama:cpu", "model:qwen2.5-0.5b")
    Config.save({"LocalGPU": "cpu"})
    return web


# ------------------------------------------------------------------------------------------------ catalog / hardware
def test_catalog_is_three_quick_models_up_to_3b():
    ids = [m.id for m in L.CATALOG]
    assert len(ids) == 3 and len(ids) == len(set(ids)) and all(m.file.endswith(".gguf") and m.size_mb > 0 for m in L.CATALOG)
    assert max(m.params_b for m in L.CATALOG) <= 3.2                                                       # nothing bigger than ~3B: answers must be quick
    d = L.BY_ID[L.DEFAULT_FAST]
    assert d.tools and d.size_mb <= 500 and "fast" in d.roles and d.min_ram_gb <= 2.0                       # the default runs on a 2 GB PC and drives commands
    assert [m.id for m in L.CATALOG if "smart" in m.roles] == ["qwen2.5-1.5b", "qwen2.5-3b"]
    assert L.BY_ID["qwen2.5-0.5b"].params == "500M" and L.BY_ID["qwen2.5-1.5b"].params == "1.5B"


@pytest.mark.parametrize("ram,smart", [(2, None), (3, None), (4, "qwen2.5-1.5b"), (6, "qwen2.5-1.5b"), (8, "qwen2.5-3b"), (32, "qwen2.5-3b")])
def test_recommendation_follows_the_memory(ram, smart):
    hw = L.Hardware(ram_gb=ram, cores=2)
    r = L.recommend(hw)
    assert r["smart"] == smart and r["fast"] == L.DEFAULT_FAST
    if smart:
        assert not L.fits(L.BY_ID[smart], hw)
    assert not L.fits(L.BY_ID[L.DEFAULT_FAST], L.Hardware(ram_gb=2.0))


def test_models_that_do_not_fit_are_flagged():
    assert L.fits(L.BY_ID["qwen2.5-3b"], L.Hardware(ram_gb=4)) and not L.fits(L.BY_ID["qwen2.5-0.5b"], L.Hardware(ram_gb=2))


def test_small_pcs_get_a_small_context_and_batch():
    m = L.BY_ID["qwen2.5-0.5b"]
    assert L._ctx_for(m, L.Hardware(ram_gb=2)) == 2048 and L._ctx_for(m, L.Hardware(ram_gb=4)) == 4096 and L._ctx_for(m, L.Hardware(ram_gb=16)) == 8192
    assert L._batch(L.Hardware(ram_gb=2)) == 256 and L._threads(m, L.Hardware(cores=2, threads=4)) == 2


WIN = ["llama-b9000-bin-win-cpu-x64.zip", "llama-b9000-bin-win-cpu-arm64.zip", "llama-b9000-bin-win-vulkan-x64.zip", "llama-b9000-bin-win-cuda-12.4-x64.zip",
       "llama-b9000-bin-win-cuda-13.1-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-13.1-x64.zip",
       "llama-b9000-bin-win-openvino-x64.zip", "llama-b9000-bin-win-hip-radeon-x64.zip", "llama-b9000-bin-win-sycl-x64.zip", "llama-b9000-bin-macos-arm64.tar.gz",
       "llama-b9000-bin-ubuntu-x64.zip", "llama-b9000-xcframework.zip"]


def test_engine_asset_selection_survives_naming_changes():
    assert L.pick_engine_assets(WIN, "cpu", "win") == ["llama-b9000-bin-win-cpu-x64.zip"]
    assert L.pick_engine_assets(WIN, "vulkan", "win") == ["llama-b9000-bin-win-vulkan-x64.zip"]
    assert L.pick_engine_assets(WIN, "cuda", "win") == ["llama-b9000-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"]      # 12.x preferred, matching runtime
    assert L.pick_engine_assets(WIN, "cpu", "linux") == ["llama-b9000-bin-ubuntu-x64.zip"]
    older = ["llama-b4000-bin-win-avx2-x64.zip", "llama-b4000-bin-win-avx512-x64.zip", "llama-b4000-bin-win-vulkan-x64.zip", "llama-b4000-bin-win-noavx-x64.zip"]
    assert L.pick_engine_assets(older, "cpu", "win") == ["llama-b4000-bin-win-avx2-x64.zip"]                    # old naming still works
    assert L.pick_engine_assets(["something-else.zip"], "cpu", "win") == []


def test_variant_choice_follows_graphics_card_and_override(web, monkeypatch):
    monkeypatch.setattr(L.sys, "platform", "win32")
    nv = L.Hardware(ram_gb=16, gpus=[{"vendor": "nvidia", "vram_gb": 8, "discrete": True, "name": "RTX 3070"}])
    amd = L.Hardware(ram_gb=16, gpus=[{"vendor": "amd", "vram_gb": 0, "discrete": True, "name": "Radeon RX 6600"}])
    igpu = L.Hardware(ram_gb=16, gpus=[{"vendor": "intel", "vram_gb": 0, "discrete": False, "name": "Intel UHD"}])
    assert L.choose_variant(nv) == "vulkan" and L.choose_variant(amd) == "vulkan" and L.choose_variant(igpu) == "cpu"       # one small download that suits every card
    Config.save({"LocalGPU": "cuda"})
    assert L.choose_variant(igpu) == "cuda" and L.base_variant() == "cuda"                                                  # a deliberate choice is honoured
    Config.save({"LocalGPU": "off"})
    assert L.choose_variant(nv) == "cpu"
    Config.save({"LocalGPU": "vulkan"})
    assert L.choose_variant(igpu) == "vulkan"
    Config.save({"LocalGPU": "auto"})
    assert L.base_variant() == "cpu"                                                                                        # the first install is the small processor build


def test_small_models_use_the_processor_engine_even_when_a_graphics_build_is_installed(ready, monkeypatch):
    monkeypatch.setattr(L, "hardware", lambda refresh=False: L.Hardware(ram_gb=16, gpus=[{"vendor": "nvidia", "vram_gb": 8, "discrete": True, "name": "RTX"}]))
    monkeypatch.setattr(L.sys, "platform", "win32")
    Config.save({"LocalGPU": "auto"})
    assert L.choose_variant() == "vulkan"
    v, _ = L.installed_engine(L.BY_ID["qwen2.5-0.5b"])
    assert v == "cpu"                                                                                                       # tiny model: processor, even though Vulkan is preferred
    v, _ = L.installed_engine(L.BY_ID["qwen2.5-3b"])
    assert v == "cpu"                                                                                                       # only the CPU build is installed: it is used for anything


def test_request_classification_for_the_fast_model():
    u = lambda t: [{"role": "user", "content": t}]                                          # noqa: E731
    assert L.looks_simple(u("open chrome")) and L.looks_simple(u("please set a timer for 5 minutes")) and L.looks_simple(u("turn the volume down"))
    assert not L.looks_simple(u("explain how black holes evaporate and why that matters for information"))
    assert not L.looks_simple(u("write me a poem about the sea, then open the window"))
    assert not L.looks_simple([])


# ------------------------------------------------------------------------------------------------ downloads
def test_engine_and_model_download_from_the_fake_servers(web, monkeypatch):
    monkeypatch.setattr(L, "IS_WIN", False)
    _publish_engine(web)
    _publish_model(web)
    assert not L.engine.configured() and L.installed_engine() == (None, None)
    Config.save({"LocalGPU": "cpu"})
    _install("engine:llama:cpu", "model:qwen2.5-0.5b")
    v, comp = L.installed_engine()
    assert v == "cpu" and comp.version() == "b9000" and comp.exe().name == "llama-server"
    assert L.model_file("qwen2.5-0.5b").is_file() and L.engine.configured()
    assert [m.id for m in L.installed_models()] == ["qwen2.5-0.5b"]
    C.manager.remove("model:qwen2.5-0.5b")
    assert not L.model_file("qwen2.5-0.5b") and not L.engine.configured() and comp.installed()          # removing a model leaves the engine alone


def test_model_download_survives_a_renamed_file_on_huggingface(web):
    m = L.BY_ID["qwen2.5-0.5b"]
    web.json[f"/api/models/{m.repo}"] = {"siblings": [{"rfilename": "README.md"}, {"rfilename": "Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"}, {"rfilename": "x-Q8_0.gguf"}]}
    web.add(f"/{m.repo}/resolve/main/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf", os.urandom(50_000))
    _install("model:qwen2.5-0.5b")
    assert L.model_file("qwen2.5-0.5b").stat().st_size == 50_000


def test_missing_model_gives_a_plain_error(web):
    t = C.manager.install("model:qwen2.5-0.5b", wait=True)
    assert t.state == "error" and t.error


def test_custom_models_are_used_in_place_and_remove_only_forgets_them(web, tmp_path):
    f = tmp_path / "mine" / "tiny-model.gguf"
    f.parent.mkdir()
    f.write_bytes(b"GGUF" + os.urandom(5000))
    cid = L.add_custom_model(str(f), "My tiny model", 0.3, tools=True)
    assert cid == "model:custom-my-tiny-model"
    assert L.model_file("custom-my-tiny-model") == f and L.find_model("custom-my-tiny-model").tools
    assert "custom-my-tiny-model" in [m.id for m in L.installed_models()]
    with pytest.raises(C.ComponentError):
        L.add_custom_model(str(tmp_path / "nope.gguf"))
    with pytest.raises(C.ComponentError):
        L.add_custom_model(str(tmp_path / "mine"))
    C.manager.remove(cid)
    assert f.exists()                                                                          # the user's file is never touched
    assert not L.model_file("custom-my-tiny-model")
    link = L.add_custom_model("https://example.org/files/other.Q4_K_M.gguf", "Linked")
    assert C.manager.get(link).url.endswith("other.Q4_K_M.gguf")


# ------------------------------------------------------------------------------------------------ running
def test_the_engine_starts_answers_and_stops(ready):
    m, j = L.engine.complete("chat", [{"role": "user", "content": "hello there"}])
    assert m.id == "qwen2.5-0.5b" and j["choices"][0]["message"]["content"] == "echo: hello there"
    assert L.engine.loaded() == ["qwen2.5-0.5b"] and L.engine.status()["loaded"]["qwen2.5-0.5b"]["pid"]
    args = json.loads((L.installed_engine()[1].exe().parent / "args.json").read_text())
    assert args[args.index("--host") + 1] == "127.0.0.1" and "-ngl" not in args and "--jinja" in args           # private, CPU only, tools enabled
    pid = L.engine.status()["loaded"]["qwen2.5-0.5b"]["pid"]
    L.engine.unload()
    assert L.engine.loaded() == []
    for _ in range(30):
        if not _alive(pid):
            break
        time.sleep(0.1)
    assert not _alive(pid)


def _alive(pid):
    try:
        import psutil
        return psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except Exception:
        return False


def test_tool_calls_come_back_as_tool_calls(ready):
    tools = [{"type": "function", "function": {"name": "open_app", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}}}}]
    msg = LLM.PROVIDERS["builtin"].chat_tools([{"role": "user", "content": "open notepad"}], tools, 0.2, 100, 30, "agent")
    assert msg.tool_calls and msg.tool_calls[0].name == "open_app" and msg.tool_calls[0].args == {"name": "notepad"}


def test_an_engine_that_rejects_jinja_is_retried_without_it(ready, monkeypatch):
    monkeypatch.setenv("FAKE_REJECT_JINJA", "1")
    m, j = L.engine.complete("chat", [{"role": "user", "content": "hi"}])
    assert j["choices"][0]["message"]["content"] == "echo: hi" and L.engine.tools_ok["qwen2.5-0.5b"] is False
    msg = LLM.PROVIDERS["builtin"].chat_tools([{"role": "user", "content": "open notepad"}], [{"type": "function", "function": {"name": "x"}}], 0.2, 50, 20, "agent")
    assert not msg.tool_calls and msg.content.startswith("echo")                                # no tools were sent, plain answer instead


def test_a_crashing_engine_gives_a_readable_error_with_the_programs_own_words(ready, monkeypatch):
    monkeypatch.setenv("FAKE_CRASH", "1")
    with pytest.raises(L.LocalError) as e:
        L.engine.complete("chat", [{"role": "user", "content": "hi"}])
    assert "no device found" in e.value.user_message and e.value.kind == "engine"


def test_idle_models_are_unloaded_and_busy_ones_are_not(ready):
    Config.save({"LocalKeepAliveMin": "10"})
    L.engine.complete("chat", [{"role": "user", "content": "hi"}])
    s = L.engine._servers["qwen2.5-0.5b"]
    s.idle_s = 1
    s.last_used = time.time() - 30
    s.busy = 1
    assert Runner.reap_once() == 0 and s.alive()                                                # in use right now: kept
    s.busy = 0
    assert Runner.reap_once() == 1 and not s.alive() and L.engine.loaded() == []
    m, j = L.engine.complete("chat", [{"role": "user", "content": "back again"}])              # loads again on demand
    assert j["choices"][0]["message"]["content"] == "echo: back again"


def test_not_enough_memory_is_reported_instead_of_freezing_the_pc(ready, monkeypatch):
    class VM:
        available = 100 * 1048576
        total = 8 * 2**30
    import psutil
    monkeypatch.setattr(psutil, "virtual_memory", lambda: VM)
    with pytest.raises(L.LocalError) as e:
        L.engine.complete("chat", [{"role": "user", "content": "hi"}])
    assert e.value.kind == "memory" and "memory" in e.value.user_message
    assert L.engine.loaded() == []


def test_missing_engine_or_model_says_what_to_do(web):
    with pytest.raises(L.LocalError) as e:
        L.engine.complete("chat", [{"role": "user", "content": "hi"}])
    assert e.value.kind == "setup" and "Local AI" in e.value.user_message


# ------------------------------------------------------------------------------------------------ choosing models
def _fake_installed(monkeypatch, ids):
    monkeypatch.setattr(L, "model_file", lambda mid: "/x/" + mid if mid in ids else None)


def test_fast_and_smart_roles_pick_the_right_model(web, monkeypatch):
    _fake_installed(monkeypatch, {"qwen2.5-0.5b", "qwen2.5-3b"})
    monkeypatch.setattr(L, "hardware", lambda refresh=False: L.Hardware(ram_gb=16))
    assert L.selected("fast").id == "qwen2.5-0.5b" and L.selected("smart").id == "qwen2.5-3b"
    u = lambda t: [{"role": "user", "content": t}]                                          # noqa: E731
    assert L.choose("interpret").id == "qwen2.5-0.5b" and L.choose("background").id == "qwen2.5-0.5b"     # commands / system jobs: the Quick one
    assert L.choose("chat", u("tell me about rome")).id == "qwen2.5-3b"                    # conversation: the capable one
    assert L.choose("agent", u("open chrome"), tools=True).id == "qwen2.5-0.5b"             # short command with tools: quick
    assert L.choose("agent", u("plan my week and compare three options for my trip to norway"), tools=True).id == "qwen2.5-3b"
    Config.save({"LocalSmartModel": "none"})
    assert L.choose("chat", u("hello")).id == "qwen2.5-0.5b"                               # "Quick model only"
    Config.save({"LocalSmartModel": ""})


def test_quick_model_talks_when_no_bigger_one_is_installed(web, monkeypatch):
    _fake_installed(monkeypatch, {"qwen2.5-0.5b"})
    monkeypatch.setattr(L, "hardware", lambda refresh=False: L.Hardware(ram_gb=2))
    assert L.choose("chat", [{"role": "user", "content": "hi"}]).id == "qwen2.5-0.5b"


def test_a_big_model_that_does_not_fit_is_not_picked_automatically(web, monkeypatch):
    _fake_installed(monkeypatch, {"qwen2.5-0.5b", "qwen2.5-3b", "qwen2.5-1.5b"})
    monkeypatch.setattr(L, "hardware", lambda refresh=False: L.Hardware(ram_gb=4))
    assert L.selected("smart").id == "qwen2.5-1.5b"
    monkeypatch.setattr(L, "hardware", lambda refresh=False: L.Hardware(ram_gb=3))
    assert L.choose("chat", [{"role": "user", "content": "hi"}]).id == "qwen2.5-0.5b"       # nothing bigger fits: the Quick one talks


def test_nothing_installed_means_no_model(web, monkeypatch):
    _fake_installed(monkeypatch, set())
    assert L.selected("fast") is None and L.selected("smart") is None and L.choose("chat") is None


# ------------------------------------------------------------------------------------------------ the provider
def test_builtin_provider_answers_through_the_normal_gateway(ready):
    Config.save({"AIMode": "local"})
    assert LLM.order("chat")[0] == "builtin" and LLM.PROVIDERS["builtin"].configured() and LLM.configured()
    assert LLM.chat([{"role": "user", "content": "good morning"}]) == "echo: good morning"
    assert LLM.last()["provider"] == "builtin" and "Qwen2.5 0.5B" in LLM.last()["model"]


def test_routing_prefers_local_for_commands_and_switches_with_the_connection(web, monkeypatch):
    Config.save({"AIMode": "auto"})
    monkeypatch.setattr(LLM, "online", lambda force=False: True)
    assert LLM.order("chat") == ["groq", "openai", "builtin", "ollama"]                       # online: conversation in the cloud first
    assert LLM.order("chat", simple=True)[:2] == ["builtin", "ollama"]                         # quick command: local first
    assert LLM.order("background")[:2] == ["builtin", "ollama"] and LLM.order("interpret")[0] == "builtin"
    monkeypatch.setattr(LLM, "online", lambda force=False: False)
    assert LLM.order("chat")[:2] == ["builtin", "ollama"]                                      # offline: everything local, at once
    Config.save({"AIMode": "cloud"})
    assert "builtin" not in LLM.order("chat") and "ollama" not in LLM.order("chat")            # cloud-only mode never touches the local engine
    Config.save({"AIMode": "local"})
    assert LLM.order("chat") == ["builtin", "ollama"]
    Config.save({"AIMode": "auto"})
    assert set(LLM.PROVIDERS) == {"builtin", "groq", "openai", "ollama"}                       # Cohere is gone


def test_ollama_is_used_only_when_running_and_allowed(web, monkeypatch):
    p = LLM.PROVIDERS["ollama"]
    monkeypatch.setattr(type(p), "running", lambda self, force=False: True)
    assert p.configured()
    Config.save({"UseOllama": "Off"})
    assert not p.configured()
    Config.save({"UseOllama": "On"})


def test_without_any_ai_the_error_points_at_the_local_model(web):
    Config.save({"AIMode": "local"})
    with pytest.raises(LLM.LLMError) as e:
        LLM.chat([{"role": "user", "content": "hi"}])
    assert "Local AI" in e.value.user_message and "Ollama" not in e.value.user_message


# ------------------------------------------------------------------------------------------------ where the engine is published
def test_engine_is_found_when_latest_release_has_only_source_code(web, monkeypatch):
    """GitHub today: llama.cpp's "Latest" release (v0.8.0) has no programs, only nightly-tag.txt naming the pre-release build that has them.
    This is why the download failed with "No download is available for Local AI engine"."""
    monkeypatch.setattr(L, "IS_WIN", False)
    exe = FAKE_SERVER.format(py=sys.executable).encode()
    web.add("/dl/nightly-tag.txt", b"b11960\n")
    web.add("/dl/llama-b11960-bin-ubuntu-x64.zip", _zip({"build/bin/llama-server": exe}))
    web.json["/repos/ggml-org/llama.cpp/releases/latest"] = {"tag_name": "v0.8.0", "assets": [{"name": "nightly-tag.txt", "browser_download_url": web.base + "/dl/nightly-tag.txt"}]}
    web.json["/repos/ggml-org/llama.cpp/releases/tags/b11960"] = {"tag_name": "b11960", "prerelease": True, "assets": [
        {"name": "llama-b11960-bin-ubuntu-x64.zip", "browser_download_url": web.base + "/dl/llama-b11960-bin-ubuntu-x64.zip"}]}
    tag, files = L._engine_component("cpu").resolve()
    assert tag == "b11960" and [n for _, n in files] == ["llama-b11960-bin-ubuntu-x64.zip"]
    _install("engine:llama:cpu")
    assert C.manager.get("engine:llama:cpu").version() == "b11960"


def test_engine_is_found_in_recent_prereleases_without_a_pointer(web, monkeypatch):
    monkeypatch.setattr(L, "IS_WIN", False)
    web.add("/dl/llama-b11958-bin-ubuntu-x64.zip", _zip({"build/bin/llama-server": b"x"}))
    web.json["/repos/ggml-org/llama.cpp/releases/latest"] = {"tag_name": "v0.8.0", "assets": [{"name": "README.md", "browser_download_url": web.base + "/dl/README.md"}]}
    web.json["/repos/ggml-org/llama.cpp/releases?per_page=15"] = [
        {"tag_name": "v0.8.0", "assets": []},
        {"tag_name": "b11960", "prerelease": True, "assets": [{"name": "llama-b11960-bin-macos-arm64.tar.gz", "browser_download_url": "x"}]},     # still uploading
        {"tag_name": "b11958", "prerelease": True, "assets": [{"name": "llama-b11958-bin-ubuntu-x64.zip", "browser_download_url": web.base + "/dl/llama-b11958-bin-ubuntu-x64.zip"}]}]
    tag, files = L._engine_component("cpu").resolve()
    assert tag == "b11958" and files


def test_current_windows_asset_names_are_understood():
    names = ["llama-b11960-bin-win-cpu-x64.zip", "llama-b11960-bin-win-cpu-arm64.zip", "llama-b11960-bin-win-opencl-adreno-arm64.zip", "llama-b11960-bin-win-cuda-12.4-x64.zip",
             "cudart-llama-bin-win-cuda-12.4-x64.zip", "llama-b11960-bin-win-cuda-13.4-x64.zip", "cudart-llama-bin-win-cuda-13.4-x64.zip", "llama-b11960-bin-win-cuda-13.4-arm64.zip",
             "llama-b11960-bin-win-vulkan-x64.zip", "llama-b11960-bin-win-vulkan-arm64.zip", "llama-b11960-bin-win-openvino-2026.4.1-x64.zip", "llama-b11960-bin-win-sycl-x64.zip",
             "llama-b11960-bin-win-rocm-10.0-x64.zip", "llama-b11960-bin-ubuntu-x64.tar.gz"]
    assert L.pick_engine_assets(names, "cpu", "win") == ["llama-b11960-bin-win-cpu-x64.zip"]
    assert L.pick_engine_assets(names, "vulkan", "win") == ["llama-b11960-bin-win-vulkan-x64.zip"]
    assert L.pick_engine_assets(names, "cuda", "win") == ["llama-b11960-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"]
    assert L.pick_engine_assets(names, "cpu", "linux") == ["llama-b11960-bin-ubuntu-x64.tar.gz"]


def test_the_command_reader_runs_on_the_quick_model_with_a_forced_json_shape(ready):
    from Backend.ai import Interpreter
    i = Interpreter.read("open crome")
    assert i.kind == "command" and i.calls == [("open", {"target": "chrome"})]
    eng = C.manager.get("engine:llama:cpu").exe().parent
    sent = json.loads((eng / "schema.json").read_text())
    assert sent["type"] == "json_schema" and sent["json_schema"]["schema"]["properties"]["kind"]["enum"] == list(Interpreter.KINDS)
    assert Interpreter.read("how are you").kind == "chat"
    Interpreter.prime(wait=True)                                                    # pre-reading the instructions works and is remembered
    assert Interpreter._primed


# ------------------------------------------------------------------------------------------------ Windows blocking the engine
BLOCKED_SCRIPT = "#!{py}\nimport sys\nsys.stderr.write('')\nsys.exit(40)\n"


def _publish_build(site, tag, script):
    name = f"llama-{tag}-bin-ubuntu-x64.zip"
    site.add("/dl/" + name, _zip({"build/bin/llama-server": script.format(py=sys.executable).encode()}))
    return {"tag_name": tag, "prerelease": True, "assets": [{"name": name, "browser_download_url": site.base + "/dl/" + name}]}


@pytest.fixture()
def blocking(web, monkeypatch):
    """Exit code 40 plays the part of STATUS_INVALID_IMAGE_HASH (Linux exit codes are one byte)."""
    monkeypatch.setattr(L, "IS_WIN", False)
    monkeypatch.setattr(Runner, "_BLOCK_CODES", Runner._BLOCK_CODES | {40})
    Config.save({"LocalTryOtherBuilds": "Off", "LocalEngineBlocked": "", "LocalBlockedBuilds": "", "LocalEnginePin_cpu": "", "LocalGPU": "cpu"})
    bad = _publish_build(web, "b200", BLOCKED_SCRIPT)
    web.json["/repos/ggml-org/llama.cpp/releases/latest"] = bad
    _publish_model(web)
    _install("engine:llama:cpu", "model:qwen2.5-0.5b")
    yield web
    Config.save({"LocalTryOtherBuilds": "On", "LocalEngineBlocked": "", "LocalBlockedBuilds": "", "LocalEnginePin_cpu": ""})


def test_a_windows_block_is_recognised_and_stops_retrying(blocking):
    events = []
    L.listeners.append(lambda ev, text: events.append(ev))
    try:
        with pytest.raises(L.LocalError) as e:
            L.engine.complete("chat", [{"role": "user", "content": "hi"}])
        assert e.value.kind == "blocked" and "Windows blocked" in e.value.user_message
        info = L.engine.blocked()
        assert info["build"] == "b200" and not L.engine.configured()                  # no more attempts with the same files
        assert events == ["blocked"]
        assert not LLM.PROVIDERS["builtin"].configured()                                # the brain moves on to the cloud / Ollama / offline parser
        L.engine.clear_block()
        assert L.engine.configured()
    finally:
        L.listeners.clear()


def test_a_build_windows_accepts_is_found_and_pinned(blocking):
    good = _publish_build(blocking, "b199", FAKE_SERVER)
    blocking.json["/repos/ggml-org/llama.cpp/releases/tags/b199"] = good
    blocking.json["/repos/ggml-org/llama.cpp/releases?per_page=20"] = [blocking.json["/repos/ggml-org/llama.cpp/releases/latest"], good]
    with pytest.raises(L.LocalError):
        L.engine.complete("chat", [{"role": "user", "content": "hi"}])
    assert L.engine_runs(C.manager.get("engine:llama:cpu")) == (False, "a DLL")
    L.engine.find_trusted_build("cpu", wait=True)
    assert C.manager.get("engine:llama:cpu").version() == "b199" and Config.get("LocalEnginePin_cpu") == "b199"
    assert not L.engine.blocked() and L.engine.configured()
    assert L.engine.complete("chat", [{"role": "user", "content": "hi"}])[1]["choices"][0]["message"]["content"] == "echo: hi"


def test_command_reader_uses_ollama_when_the_engine_is_blocked(blocking, monkeypatch):
    from Backend.ai import Interpreter
    with pytest.raises(L.LocalError):
        L.engine.complete("chat", [{"role": "user", "content": "hi"}])
    p = LLM.PROVIDERS["ollama"]
    monkeypatch.setattr(type(p), "running", lambda self, force=False: True)
    monkeypatch.setattr(type(p), "small_model", lambda self: "qwen2.5:0.5b")
    sent = {}
    monkeypatch.setattr(type(p), "chat_json", lambda self, msgs, schema, timeout=30, model="": sent.update(schema=schema) or
                        '{"kind":"command","calls":[{"tool":"open","args":{"target":"chrome"}}]}')
    assert Interpreter.available()
    assert Interpreter.read("open crome").calls == [("open", {"target": "chrome"})]
    assert sent["schema"]["properties"]["kind"]["enum"] == list(Interpreter.KINDS)
