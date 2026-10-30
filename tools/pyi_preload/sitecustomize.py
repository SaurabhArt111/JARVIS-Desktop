# -*- coding: utf-8 -*-
"""Used ONLY while building the .exe (build_exe.bat puts this folder on PYTHONPATH).

PyInstaller imports every package of the program, one after the other, in a helper process to find their DLLs. On Windows, loading ONNX Runtime
AFTER Qt / scipy / scikit-learn crashes that process with an access violation (exit code 3221225477, "Isolated subprocess crashed while importing
package 'openwakeword'"). main.py avoids the same crash at run time by importing onnxruntime first; this does the same for the build helper.
"""
try:
    import onnxruntime  # noqa: F401
except Exception:
    pass
