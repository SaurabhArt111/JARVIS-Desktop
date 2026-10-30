# -*- coding: utf-8 -*-
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def test_build_script_loads_onnx_first_and_does_not_embed_the_keys():
    bat = (ROOT / "build_exe.bat").read_text(encoding="utf-8")
    assert "PYTHONPATH" in bat and "pyi_preload" in bat and "--collect-data openwakeword" in bat
    assert "--add-data \".env" not in bat and ".env;" not in bat                      # keys must never be packed into the .exe
    assert (ROOT / "tools" / "pyi_preload" / "sitecustomize.py").read_text(encoding="utf-8").count("import onnxruntime") == 1
    for res in ("Icons", "Graphics", "Voice"):
        assert (ROOT / "Frontend" / res).is_dir() and f"Frontend\\{res}" in bat


def test_the_exe_shortcut_starts_the_exe_itself(monkeypatch, tmp_path):
    from Frontend.GUI import appicon
    seen = {}
    monkeypatch.setattr(appicon.sys, "platform", "win32")
    monkeypatch.setattr(appicon.sys, "frozen", True, raising=False)
    monkeypatch.setattr(appicon.sys, "executable", str(tmp_path / "JARVIS.exe"))
    monkeypatch.setattr(appicon, "export", lambda: (tmp_path / "a.png", tmp_path / "a.ico"))
    def run(cmd, **kw):
        seen["cmd"] = cmd
        return SimpleNamespace(returncode=0, stdout="C:\\Desktop\\Jarvis.lnk\n", stderr="")
    monkeypatch.setattr(appicon.subprocess, "run", run)
    ok, _ = appicon.create_shortcut()
    cmd = seen["cmd"]
    assert ok and cmd[-4] == str(tmp_path / "JARVIS.exe") and cmd[-3] == "-" and "$s.Arguments" not in cmd[3]
