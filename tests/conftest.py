# -*- coding: utf-8 -*-
"""Tests run against a throw-away data folder and settings file - never your real ones."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="jarvis_test_")
os.environ["JARVIS_ENV"] = str(Path(_tmp) / ".env")
os.environ["JARVIS_DATA"] = str(Path(_tmp) / "Data")
os.environ["JARVIS_PICTURES"] = str(Path(_tmp) / "Pictures" / "Jarvis")
os.environ["JARVIS_DOCUMENTS"] = str(Path(_tmp) / "Documents" / "Jarvis")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# One QApplication (with widgets) for the whole run - a plain QCoreApplication created by one test would make every later widget test abort.
from PyQt5.QtWidgets import QApplication  # noqa: E402

_qapp = QApplication.instance() or QApplication([])


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_timers(tmp_path, monkeypatch):
    """Running timers are saved to a file; keep each test's timers to itself."""
    from Backend.productivity import Scheduler
    monkeypatch.setattr(Scheduler, "TIMERS_PATH", tmp_path / "timers.json")
