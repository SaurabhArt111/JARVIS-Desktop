# -*- mode: python ; coding: utf-8 -*-
# Builds dist\JARVIS.exe (one file, no console).   python -m PyInstaller --noconfirm --clean JARVIS.spec   (build_exe.bat does this)
#
# * openwakeword, scikit-learn and SciPy are left out: Jarvis runs the wake word models with ONNX Runtime itself (Backend/voice/OnnxWake.py).
#   That removes about 150 MB and the build crash "Isolated subprocess crashed while importing package 'openwakeword'".
# * tools/pyi_preload is on the search path: PyInstaller hands it to its helper process, which then loads ONNX Runtime first (see the file).
# * The AI engine, models and speech engine are NOT bundled - Jarvis downloads them (Local AI page); your settings and keys are never packed.
import importlib.util
import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(SPECPATH)
PRELOAD = os.path.join(ROOT, "tools", "pyi_preload")
datas = [(os.path.join(ROOT, "Frontend", d), os.path.join("Frontend", d)) for d in ("Icons", "Graphics", "Voice")]
binaries, hidden = [], []
if importlib.util.find_spec("pvporcupine"):                      # optional: Porcupine wake word (your access key), with its DLL
    d, b, h = collect_all("pvporcupine")
    datas += d; binaries += b; hidden += h

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT, PRELOAD],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["openwakeword", "sklearn", "scipy", "tflite_runtime", "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="JARVIS",
    debug=False, strip=False, upx=False, runtime_tmpdir=None,
    console=False,
    icon=os.path.join(ROOT, "Frontend", "Graphics", "Jarvis.ico"),
    version=os.path.join(ROOT, "version_info.txt"),
)
