# -*- coding: utf-8 -*-
"""Writes auto-py-to-exe.json - the settings for building JARVIS.exe in auto-py-to-exe - with the full paths of THIS folder.

    python tools\\autopytoexe_config.py          then      auto-py-to-exe --config auto-py-to-exe.json
(build_with_auto_py_to_exe.bat does both.) Or in auto-py-to-exe: Settings > Configuration > Import Config From JSON File.

It sets what the build needs and auto-py-to-exe does not know by itself: one file, no console, the JARVIS icon, name and version info, the
Frontend resources, and - the fix for "Isolated subprocess crashed while importing package 'openwakeword'" - openwakeword / scikit-learn /
SciPy left out (Jarvis runs the wake word with ONNX Runtime itself) plus tools\\pyi_preload on the search path (ONNX Runtime loads first in
PyInstaller's helper process).
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEP = ";" if os.name == "nt" else ":"


def config() -> dict:
    p = lambda *a: os.path.join(ROOT, *a).replace("\\", "/")          # noqa: E731
    opts = [{"optionDest": "noconfirm", "value": True},
            {"optionDest": "filenames", "value": p("main.py")},
            {"optionDest": "onefile", "value": True},
            {"optionDest": "console", "value": False},
            {"optionDest": "icon_file", "value": p("Frontend", "Graphics", "Jarvis.ico")},
            {"optionDest": "name", "value": "JARVIS"},
            {"optionDest": "clean_build", "value": True},
            {"optionDest": "version_file", "value": p("version_info.txt")},
            {"optionDest": "pathex", "value": p("tools", "pyi_preload")}]
    for d in ("Icons", "Graphics", "Voice"):
        opts.append({"optionDest": "datas", "value": f"{p('Frontend', d)}{SEP}Frontend/{d}/"})
    for m in ("openwakeword", "sklearn", "scipy", "tflite_runtime", "matplotlib", "IPython", "pytest"):
        opts.append({"optionDest": "excludes", "value": m})
    try:
        import importlib.util
        if importlib.util.find_spec("pvporcupine"):
            opts.append({"optionDest": "collect_all", "value": "pvporcupine"})
    except Exception:
        pass
    return {"version": "auto-py-to-exe-configuration_v1", "pyinstallerOptions": opts,
            "nonPyinstallerOptions": {"increaseRecursionLimit": True, "manualArguments": ""}}


if __name__ == "__main__":
    out = os.path.join(ROOT, "auto-py-to-exe.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(config(), f, indent=2)
    print("Wrote", out)
    sys.exit(0)
