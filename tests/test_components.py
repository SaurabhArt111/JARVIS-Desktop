# -*- coding: utf-8 -*-
import hashlib
import io
import os
import tarfile
import threading
import zipfile
from pathlib import Path

import pytest

from Backend.addons import Components as C
from fakeweb import Site


@pytest.fixture()
def site():
    s = Site()
    yield s
    s.close()


@pytest.fixture(autouse=True)
def comp_root(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_COMPONENTS", str(tmp_path / "Components"))
    C.manager.tasks.clear()
    yield


def blob(n=3_000_000):
    return os.urandom(n)


def test_download_verifies_the_servers_checksum_and_reports_progress(site, tmp_path):
    data = blob(); site.add("/m.gguf", data)
    seen = []
    p = C.download(site.base + "/m.gguf", tmp_path / "m.gguf", lambda f, t: seen.append((f, t)))
    assert p.read_bytes() == data and not (tmp_path / "m.gguf.part").exists()
    assert seen[-1][0] == 1.0 and any("MB" in t for _, t in seen)


def test_a_damaged_download_is_rejected_and_not_kept(site, tmp_path):
    data = blob(1_000_000); site.add("/m.gguf", data); site.etag["/m.gguf"] = "0" * 64
    with pytest.raises(C.ComponentError, match="Checksum"):
        C.download(site.base + "/m.gguf", tmp_path / "m.gguf")
    assert not (tmp_path / "m.gguf").exists() and not (tmp_path / "m.gguf.part").exists()


def test_an_interrupted_download_resumes_where_it_stopped(site, tmp_path, monkeypatch):
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    data = blob(); site.add("/m.gguf", data); site.fail_first["/m.gguf"] = 1
    p = C.download(site.base + "/m.gguf", tmp_path / "m.gguf")
    assert p.read_bytes() == data
    assert any(r and r.startswith("bytes=") and r != "bytes=0-" for _, r in site.hits)          # the second request continued, it did not restart


def test_missing_file_is_a_clear_error_and_not_retried_for_ever(site, tmp_path):
    with pytest.raises(C.ComponentError, match="not found"):
        C.download(site.base + "/nope.gguf", tmp_path / "x")
    assert len(site.hits) == 1


def test_cancel_stops_the_download(site, tmp_path):
    site.add("/m.gguf", blob(8_000_000))
    ev = threading.Event(); ev.set()
    with pytest.raises(C.Cancelled):
        C.download(site.base + "/m.gguf", tmp_path / "m.gguf", cancel=ev)
    assert not (tmp_path / "m.gguf").exists()


def test_not_enough_disk_space_is_reported_before_downloading(site, tmp_path, monkeypatch):
    site.add("/m.gguf", blob(1_000_000))
    monkeypatch.setattr(C, "free_space", lambda p: 10 << 20)
    with pytest.raises(C.ComponentError, match="disk space"):
        C.download(site.base + "/m.gguf", tmp_path / "m.gguf", expected_size=500 << 20)


def _zip(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return b.getvalue()


def test_extract_blocks_path_tricks(tmp_path):
    bad = tmp_path / "bad.zip"; bad.write_bytes(_zip({"../evil.txt": b"x"}))
    with pytest.raises(C.ComponentError, match="unsafe"):
        C.extract(bad, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()
    tb = io.BytesIO()
    with tarfile.open(fileobj=tb, mode="w:gz") as t:
        info = tarfile.TarInfo("../../evil2.txt"); info.size = 1; t.addfile(info, io.BytesIO(b"x"))
    (tmp_path / "bad.tgz").write_bytes(tb.getvalue())
    with pytest.raises(C.ComponentError, match="unsafe"):
        C.extract(tmp_path / "bad.tgz", tmp_path / "out2")


def test_extract_unpacks_zip_and_tar(tmp_path):
    z = tmp_path / "a.zip"; z.write_bytes(_zip({"bin/tool.exe": b"MZ", "readme.txt": b"hi"}))
    names = C.extract(z, tmp_path / "o1")
    assert sorted(names) == ["bin/tool.exe", "readme.txt"] and C.find_file(tmp_path / "o1", "TOOL.EXE").read_bytes() == b"MZ"
    tb = io.BytesIO()
    with tarfile.open(fileobj=tb, mode="w:gz") as t:
        info = tarfile.TarInfo("llama/llama-server"); info.size = 2; info.mode = 0o755; t.addfile(info, io.BytesIO(b"ok"))
    (tmp_path / "a.tgz").write_bytes(tb.getvalue())
    C.extract(tmp_path / "a.tgz", tmp_path / "o2")
    assert C.find_file(tmp_path / "o2", "llama-server").read_bytes() == b"ok"


def test_download_component_installs_lists_and_removes(site):
    data = blob(200_000); site.add("/model.gguf", data)
    comp = C.DownloadComponent(id="model:test", title="Test model", group="AI models", url=site.base + "/model.gguf", filename="test.gguf", size_mb=1)
    C.manager.register(comp)
    assert not comp.installed()
    events = []
    cb = lambda t: events.append((t.state, round(t.progress, 2)))            # noqa: E731
    C.manager.listeners.append(cb)
    task = C.manager.install("model:test", wait=True)
    C.manager.listeners.remove(cb)
    assert task.state == "done" and comp.installed() and comp.path().read_bytes() == data
    assert comp.size() == len(data) and C.manifest()["model:test"]["file"] == "test.gguf"
    assert events[0][0] == "running" and events[-1] == ("done", 1.0)
    assert C.manager.ensure(["model:test"]) == []                     # already there: nothing to do
    C.manager.remove("model:test")
    assert not comp.installed() and not comp.dir().exists() and "model:test" not in C.manifest()


def test_failed_install_is_reported_on_the_task(site):
    comp = C.DownloadComponent(id="model:gone", title="Gone", group="AI models", url=site.base + "/missing.gguf", filename="g.gguf")
    C.manager.register(comp)
    t = C.manager.install("model:gone", wait=True)
    assert t.state == "error" and "not found" in t.error and not comp.installed()


def test_two_installs_of_the_same_component_share_one_task(site):
    site.add("/m.bin", blob(50_000))
    comp = C.DownloadComponent(id="model:dup", title="Dup", group="g", url=site.base + "/m.bin", filename="d.bin")
    C.manager.register(comp)
    gate = threading.Event()
    real = comp.install
    comp.install = lambda p, c: (gate.wait(5), real(p, c))
    t1 = C.manager.install("model:dup")
    t2 = C.manager.install("model:dup")
    assert t1 is t2 and C.manager.busy("model:dup")
    with pytest.raises(C.ComponentError, match="cancel"):
        C.manager.remove("model:dup")
    gate.set(); t1_thread = [t for t in threading.enumerate() if t.name == "install-model:dup"]
    for th in t1_thread:
        th.join(10)
    assert comp.installed()


def test_archive_component_downloads_unpacks_and_finds_the_program(site):
    site.add("/engine.zip", _zip({"build/bin/llama-server.exe": b"MZ-server", "build/bin/ggml.dll": b"dll"}))
    comp = C.ArchiveComponent(id="engine:test", title="Engine", group="Engine", exe_names=("llama-server.exe", "llama-server"),
                              resolve=lambda: ("b123", [(site.base + "/engine.zip", "engine.zip")]))
    C.manager.register(comp)
    assert C.manager.install("engine:test", wait=True).state == "done"
    assert comp.installed() and comp.exe().name == "llama-server.exe" and comp.version() == "b123"
    assert not list(C.root().glob("jarvis_dl_*")) and not comp.dir().with_name(comp.dir().name + ".new").exists()      # no leftovers


def test_archive_without_the_program_is_an_error_and_keeps_the_old_install(site):
    site.add("/e1.zip", _zip({"bin/server": b"v1"}))
    site.add("/e2.zip", _zip({"bin/other": b"v2"}))
    state = {"url": "/e1.zip"}
    comp = C.ArchiveComponent(id="engine:keep", title="E", group="g", exe_names=("server",), resolve=lambda: ("1", [(site.base + state["url"], "e.zip")]))
    C.manager.register(comp)
    C.manager.install("engine:keep", wait=True)
    state["url"] = "/e2.zip"
    assert C.manager.install("engine:keep", wait=True).state == "error"
    assert comp.installed() and comp.exe().read_bytes() == b"v1"


def test_remove_refuses_anything_outside_the_components_folder(tmp_path, monkeypatch):
    outside = tmp_path / "precious"; outside.mkdir(); (outside / "a.txt").write_text("keep")
    comp = C.Component(id="evil", title="Evil", group="g")
    monkeypatch.setattr(comp, "dir", lambda: outside)
    with pytest.raises(C.ComponentError, match="outside"):
        comp.remove()
    assert (outside / "a.txt").exists()
    root_comp = C.Component(id="root", title="R", group="g")
    monkeypatch.setattr(root_comp, "dir", lambda: C.root())
    with pytest.raises(C.ComponentError):
        root_comp.remove()


def test_pip_component_is_not_available_in_the_packaged_app(monkeypatch):
    comp = C.PipComponent(id="pip:x", title="X", group="Add-ons", package="nonexistent-pkg-xyz", import_name="nonexistent_pkg_xyz")
    monkeypatch.setattr(C.sys, "frozen", True, raising=False)
    C.manager.register(comp)
    t = C.manager.install("pip:x", wait=True)
    assert t.state == "error" and "packaged" in t.error


def test_activate_paths_appends_the_add_on_folder(tmp_path):
    C.py_dir().mkdir(parents=True, exist_ok=True)
    import sys
    before = list(sys.path)
    try:
        C.activate_paths()
        assert str(C.py_dir()) in sys.path and sys.path.index(str(C.py_dir())) == len(sys.path) - 1
    finally:
        sys.path[:] = before


def test_safety_layer_still_refuses_spoken_deletion_of_models():
    from Backend.core import Safety
    assert Safety.is_delete_request("delete the downloaded model") and not Safety.is_temp_cleanup_request("delete the downloaded model")
