# -*- coding: utf-8 -*-
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def test_the_build_leaves_out_the_packages_that_crashed_it_and_never_packs_the_keys():
    spec = (ROOT / "JARVIS.spec").read_text(encoding="utf-8")
    bat = (ROOT / "build_exe.bat").read_text(encoding="utf-8")
    assert "JARVIS.spec" in bat and "PyInstaller" in bat
    for mod in ("openwakeword", "sklearn", "scipy"):                                  # what made PyInstaller's helper process crash
        assert f'"{mod}"' in spec
    assert "PRELOAD" in spec and "pyi_preload" in spec and "version_info.txt" in spec and "console=False" in spec
    datas = [ln for ln in spec.splitlines() if "datas" in ln and not ln.lstrip().startswith("#")]
    assert datas and not any(".env" in ln for ln in datas) and "--add-data" not in bat  # keys must never be packed into the .exe
    assert (ROOT / "tools" / "pyi_preload" / "sitecustomize.py").read_text(encoding="utf-8").count("import onnxruntime") == 1
    for res in ("Icons", "Graphics", "Voice"):
        assert (ROOT / "Frontend" / res).is_dir() and f'"{res}"' in spec


def test_the_auto_py_to_exe_settings_carry_the_same_fix():
    import importlib.util
    sp = importlib.util.spec_from_file_location("apte", ROOT / "tools" / "autopytoexe_config.py")
    mod = importlib.util.module_from_spec(sp); sp.loader.exec_module(mod)
    cfg = mod.config()
    opts = {}
    for o in cfg["pyinstallerOptions"]:
        opts.setdefault(o["optionDest"], []).append(o["value"])
    assert cfg["version"] == "auto-py-to-exe-configuration_v1"
    assert opts["onefile"] == [True] and opts["console"] == [False] and opts["name"] == ["JARVIS"]
    assert {"openwakeword", "sklearn", "scipy"} <= set(opts["excludes"])
    assert opts["pathex"][0].endswith("tools/pyi_preload") and opts["icon_file"][0].endswith("Jarvis.ico")
    assert len(opts["datas"]) == 3 and not any(".env" in d for d in opts["datas"])
    assert opts["filenames"][0].endswith("main.py") and "\\" not in opts["filenames"][0]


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


def test_jarvis_own_window_is_listed_as_jarvis_not_python():
    import os
    from Backend.system import WindowControl as WC
    from Frontend.GUI import appicons
    assert WC._proc(os.getpid()) == "JARVIS.exe"                    # from source the process is pythonw.exe
    assert appicons.friendly("JARVIS.exe") == "JARVIS"
    assert os.path.exists(appicons._OWN_ICON) and not appicons.pixmap("", "JARVIS", 32).isNull()
