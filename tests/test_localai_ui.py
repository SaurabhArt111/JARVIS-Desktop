# -*- coding: utf-8 -*-
"""The Local AI & add-ons page: rows, states, buttons, progress, remove, custom models, feature switches. Nothing is downloaded - installed files are faked."""
import pytest
from PyQt5.QtWidgets import QDialog, QMessageBox, QPushButton

from Backend.addons import Components as C, Features
from Backend.core import Config
from Backend.ai import LocalLLM as L
from Frontend.GUI.pages import localai as P


def fake_install(cid, data=b"0" * 1000):
    comp = C.manager.get(cid)
    if cid.startswith("engine:llama"):
        d = C.path_of(cid)
        (d / "bin").mkdir(parents=True, exist_ok=True)
        (d / "bin" / "llama-server").write_text("x")
        C.record(cid, "b9000", 30 << 20)
    else:
        comp.path().parent.mkdir(parents=True, exist_ok=True)
        comp.path().write_bytes(data)
        C.record(cid, "Q4_K_M", len(data), file=comp.filename)


@pytest.fixture()
def page(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_COMPONENTS", str(tmp_path / "Components"))
    monkeypatch.setattr(L, "_custom_path", lambda: tmp_path / "custom_models.json")
    monkeypatch.setattr(L, "_hw", L.Hardware(ram_gb=16, free_gb=9, cores=8, threads=16, gpus=[]))
    monkeypatch.setattr(L, "hardware", lambda refresh=False: L._hw)
    C.manager.tasks.clear()
    L.refresh_components()
    Config.save({"LocalSetup": "done", "LocalAI": "On", "LocalFastModel": "", "LocalSmartModel": "", "STTEngine": "google", "WakeEngine": "auto", "LocalGPU": "auto"})
    started = []
    monkeypatch.setattr(C.manager, "install", lambda cid, **kw: started.append(cid))
    pg = P.LocalAIPage()
    pg.resize(1000, 900)
    pg.show()
    toasts = []
    pg.toast.connect(lambda *a: toasts.append(a))
    pg.toasts, pg.started = toasts, started
    yield pg
    pg.hide()
    pg.deleteLater()
    L.refresh_components()


def buttons(pg, text):
    return [b for b in pg.findChildren(QPushButton) if b.text().startswith(text)]


def rows(pg):
    return pg.findChildren(P.CompRow)


def test_page_lists_every_model_and_offers_downloads(page):
    names = [r.findChildren(P.QLabel)[0].text() for r in rows(page)]
    for m in L.CATALOG:
        assert m.name in names
    assert len(buttons(page, "Download ·")) >= len(L.CATALOG)
    assert page.state_pill.label.text().startswith("Not set up")


def test_download_button_starts_the_install(page):
    buttons(page, "Download ·")[0].click()
    assert page.started and page.started[0].startswith(("model:", "engine:"))


def test_installed_model_shows_state_and_remove_asks_first(page, monkeypatch):
    fake_install("engine:llama:cpu")
    fake_install("model:qwen2.5-0.5b")
    page.rebuild()
    assert page.state_pill.label.text().startswith("Ready")
    assert any(l.text().startswith("Installed") for l in page.findChildren(P.QLabel))
    comp = C.manager.get("model:qwen2.5-0.5b")
    monkeypatch.setattr(P.QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    page._remove(comp)
    assert comp.installed()                                                       # "No" keeps it
    monkeypatch.setattr(P.QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    page._remove(comp)
    assert not comp.installed()
    assert any(t[0] == "success" for t in page.toasts)


def test_progress_updates_in_place_without_rebuilding(page):
    cid = "model:qwen2.5-0.5b"
    task = C.Task(cid, state="running", progress=0.25, text="Downloading 100 MB of 400 MB")
    C.manager.tasks[cid] = task
    page.rebuild()
    assert cid in page.bars
    bar, txt = page.bars[cid][0]
    task.progress, task.text = 0.6, "Downloading 240 MB of 400 MB"
    page._on_task(task)
    assert all(b.value() == 600 and "240" in t.text() for b, t in page.bars[cid])   # every place it is shown
    assert page.bars[cid][0][0] is bar                                            # same widgets - no flicker


def test_failed_download_toasts_and_offers_retry(page):
    cid = "model:qwen2.5-0.5b"
    task = C.Task(cid, state="error", error="no connection")
    C.manager.tasks[cid] = task
    page._on_task(task)
    assert page.toasts[-1][0] == "error" and "no connection" in page.toasts[-1][2]
    page.rebuild()
    assert any(l.text() == "Failed" for l in page.findChildren(P.QLabel))


def test_use_as_smart_saves_the_choice(page):
    fake_install("engine:llama:cpu")
    fake_install("model:qwen2.5-1.5b")
    fake_install("model:qwen2.5-3b")
    page.rebuild()
    assert L.selected("smart").id == "qwen2.5-3b"                                 # the biggest installed one that fits is picked by itself
    b = buttons(page, "Use as smart")
    assert len(b) == 1                                                            # ... so only the other one is offered
    b[0].click()
    assert Config.get("LocalSmartModel") == "qwen2.5-1.5b" and L.selected("smart").id == "qwen2.5-1.5b"


def test_custom_model_from_file_is_listed_and_forgettable(page, tmp_path, monkeypatch):
    f = tmp_path / "my-model.gguf"
    f.write_bytes(b"GGUF" + b"0" * 2048)

    class Dlg:
        def __init__(self, *a, **k):
            self.vals = {"name": "My Model", "params": "0,5", "tools": "yes"}
        validator = None
        def exec_(self):
            return QDialog.Accepted
        def value(self, k):
            return self.vals[k]
    monkeypatch.setattr(P, "EditDialog", Dlg)
    page._add_custom(str(f))
    page.rebuild()
    assert any("My Model" in l.text() for l in page.findChildren(P.QLabel))
    comp = C.manager.get("model:custom-my-model")
    assert comp is not None and comp.installed()
    monkeypatch.setattr(P.QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    page._remove(comp)
    assert f.exists()                                                             # only the listing goes, never your file
    assert C.manager.get("model:custom-my-model") is None


def test_bad_custom_file_is_refused_with_a_message(page, tmp_path, monkeypatch):
    class Dlg:
        def __init__(self, *a, **k): pass
        validator = None
        def exec_(self): return QDialog.Accepted
        def value(self, k): return {"name": "x", "params": "1", "tools": "no"}[k]
    monkeypatch.setattr(P, "EditDialog", Dlg)
    page._add_custom(str(tmp_path / "missing.gguf"))
    assert page.toasts and page.toasts[-1][0] == "warn"


def test_feature_switch_on_downloads_and_off_keeps_files(page, monkeypatch):
    ensured = []
    monkeypatch.setattr(C.manager, "ensure", lambda ids, wait=False: ensured.append(list(ids)) or [object()])
    page._toggle_feature("whisper", True)
    assert Config.get("STTEngine") == "whisper"
    assert ensured and any(i == "engine:whisper" for i in ensured[0]) and any(i.startswith("stt:whisper:") for i in ensured[0])
    page._toggle_feature("whisper", False)
    assert Config.get("STTEngine") == "google"
    assert len(ensured) == 1                                                      # switching off downloads nothing


def test_setup_card_offers_one_click_then_shows_progress(page, monkeypatch):
    ensured = []
    monkeypatch.setattr(C.manager, "ensure", lambda ids, wait=False: ensured.append(list(ids)) or [])
    page.rebuild()
    assert buttons(page, "Set up now")                                            # nothing installed: one clear button
    buttons(page, "Set up now")[0].click()
    assert ensured and ensured[0][0].startswith("engine:llama:") and ensured[0][1] == "model:" + L.DEFAULT_FAST
    cid = "model:" + L.DEFAULT_FAST
    C.manager.tasks[cid] = C.Task(cid, state="running", progress=0.3, text="Downloading 120 MB of 400 MB")
    monkeypatch.setattr(C.manager, "busy", lambda c: c == cid)
    page.rebuild()
    assert not buttons(page, "Set up now")
    assert any(l.text() == "Setting up Jarvis AI" for l in page.findChildren(P.QLabel)) and cid in page.bars


def test_remove_from_a_rows_own_button_does_not_crash(page, monkeypatch):
    """The crash from the video: a row's Remove button rebuilt the page - deleting that very row - while its click was still running."""
    fake_install("engine:llama:cpu")
    fake_install("model:qwen2.5-0.5b")
    page.rebuild()
    monkeypatch.setattr(P.QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    row = next(r for r in rows(page) if "Qwen2.5 0.5B" in r.findChildren(P.QLabel)[0].text())
    btn = next(b for b in row.findChildren(P.IconButton) if "Remove" in b.toolTip())
    btn.click()                                                                   # removes, then the page refreshes a moment later
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtCore import QEvent
    for _ in range(5):
        QApplication.processEvents()
    page._rebuild_timer.timeout.emit()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not C.manager.get("model:qwen2.5-0.5b").installed()


def test_page_builds_in_light_theme(page):
    from Frontend.GUI import theme
    theme.apply("Light", "Blue", "Medium")
    try:
        page.rebuild()
        assert rows(page)
    finally:
        theme.apply("Dark", "Blue", "Medium")
