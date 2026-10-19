# -*- coding: utf-8 -*-
"""Tests run against a throw-away data folder and settings file - never your real ones."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="jarvis_test_")
os.environ["JARVIS_ENV"] = str(Path(_tmp) / ".env")
os.environ["JARVIS_DATA"] = str(Path(_tmp) / "Data")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# One QApplication (with widgets) for the whole run - a plain QCoreApplication created by one test would make every later widget test abort.
from PyQt5.QtWidgets import QApplication  # noqa: E402

_qapp = QApplication.instance() or QApplication([])
