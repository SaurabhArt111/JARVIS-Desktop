# -*- coding: utf-8 -*-
"""Island modules and live activities: the focus timer, water log and file shelf behind them, the deck's pages, and the moments the
island shows by itself (copied, charger, focus finished, files dropped on it)."""
import datetime as dt
import time

import pytest
from PyQt5.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt5.QtGui import QDropEvent, QDragEnterEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from Backend.core import Config
from Backend.productivity import Focus as F
from fake_engine import FakeEngine


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_ISLAND_STATE", str(tmp_path))
    return tmp_path


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from Frontend.GUI import theme
    theme.apply("Dark", "Blue", "Medium")
    return a


@pytest.fixture()
def isl(app):
    Config.save({"IslandEnabled": "On", "IslandMini": "On", "IslandShape": "Pill", "IslandDeck": "On", "IslandDeckHover": "On", "IslandActivities": "On",
                 "IslandModules": "music,today,focus,todo,shelf,clipboard,water,system"})
    from Frontend.GUI.island.island import DynamicIsland
    eng = FakeEngine()
    w = DynamicIsland(eng)
    w.show_idle()
    QTest.qWait(150)
    yield w, eng
    w.collapse()
    w._hide_now()


# ------------------------------------------------------------------------------------------------ state behind the modules
def test_focus_timer_runs_pauses_resumes_and_finishes_once():
    t0 = 1_000_000.0
    F.start("focus", now=t0)
    assert F.remaining(now=t0 + 60) == pytest.approx(24 * 60)
    F.pause(now=t0 + 60)
    assert F.remaining(now=t0 + 9999) == pytest.approx(24 * 60)              # paused: time stands still
    F.resume(now=t0 + 100)
    assert F.remaining(now=t0 + 160) == pytest.approx(23 * 60)
    assert F.finished(now=t0 + 100 + 24 * 60 + 1) == "Focus time"
    assert F.finished(now=t0 + 100 + 24 * 60 + 2) is None                   # announced once
    assert F.focus()["done"] == 1
    F.reset("short")
    assert F.remaining() == 5 * 60 and not F.focus()["running"]


def test_water_log_adds_up_by_hour():
    F.drink(250, dt.datetime.now().replace(hour=9))
    d = F.drink(500, dt.datetime.now().replace(hour=9))
    assert d["ml"] == 750 and d["hours"][9] == 750 and d["goal"] == 2000


def test_shelf_references_files_and_never_touches_them(tmp_path):
    a = tmp_path / "a.txt"; a.write_text("hello")
    folder = tmp_path / "Project"; folder.mkdir()
    items = F.shelf_add([a, folder, tmp_path / "missing.txt"])
    assert [i["name"] for i in items] == ["a.txt", "Project"] and items[1]["folder"]
    F.shelf_add([a])
    assert len(F.shelf()) == 2                                                 # no duplicates
    F.shelf_clear()
    assert F.shelf() == [] and a.exists() and folder.exists()


# ------------------------------------------------------------------------------------------------ the deck
def test_deck_pages_follow_the_setting_and_wrap_around(isl):
    w, eng = isl
    Config.save({"IslandModules": "today,focus,shelf"})
    w.show_deck()
    QTest.qWait(450)
    d = w._deck
    assert w.mode == "deck" and d.keys == ["today", "focus", "shelf"]
    d.go_key("focus"); assert d.current() == "focus"
    d.step(1); d.step(1)
    assert d.current() == "today"                                              # wraps round
    Config.save({"IslandModules": "music,today,focus,todo,shelf,clipboard,water,system"})


def test_every_module_builds(isl):
    w, eng = isl
    w.show_deck("water")
    QTest.qWait(400)
    assert set(w._deck.pages) == {"music", "today", "focus", "todo", "shelf", "clipboard", "water", "system"}
    for k in w._deck.keys:
        w._deck.go_key(k)
        QTest.qWait(20)
        assert w._deck.current() == k


def test_todo_module_ticks_off_and_adds_tasks(isl, tmp_path, monkeypatch):
    from Backend.productivity import Tasks
    monkeypatch.setattr(Tasks, "PATH", tmp_path / "tasks.json")
    Tasks.add("Write the report", dt.date.today())
    w, eng = isl
    w.show_deck("todo"); QTest.qWait(400)
    todo = w._deck.pages["todo"]
    todo.add_edit.setText("Buy milk"); todo._add()
    assert {t["title"] for t in Tasks.open_tasks()} == {"Write the report", "Buy milk"}
    tid = next(t["id"] for t in Tasks.open_tasks() if t["title"] == "Write the report")
    todo._done(tid); QTest.qWait(320)
    assert todo.big.text() == "1/1"


def test_files_dropped_on_the_island_land_on_the_shelf(isl, tmp_path):
    w, eng = isl
    f = tmp_path / "photo.png"; f.write_bytes(b"x")
    md = QMimeData(); md.setUrls([QUrl.fromLocalFile(str(f))])
    w.dragEnterEvent(QDragEnterEvent(QPoint(350, 20), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier))
    QTest.qWait(400)
    assert w.mode == "deck" and w._deck.current() == "shelf"
    w.dropEvent(QDropEvent(QPointF(350, 60), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier))
    assert [i["name"] for i in F.shelf()] == ["photo.png"]


def test_hovering_the_idle_island_opens_the_deck(isl):
    w, eng = isl
    w._hover = True
    w._hover_open()
    QTest.qWait(400)
    assert w.mode == "deck"


# ------------------------------------------------------------------------------------------------ live activities
def test_activity_shows_only_when_the_island_is_free(isl):
    w, eng = isl
    w.show_activity({"icon": "battery-charging", "title": "Charging", "sub": "Charger connected", "value": "70%", "color": "#30D158"})
    QTest.qWait(400)
    assert w.mode == "activity" and w.pill.width() < 460 and w.pill.height() < 80
    w.show_chat(focus=False); QTest.qWait(300)
    w.show_activity({"icon": "clipboard", "title": "Copied", "sub": "Text"})
    assert w.mode == "chat"                                                    # never interrupts a conversation


def test_copying_shows_a_moment_and_keeps_the_text_in_memory(isl):
    from Frontend.GUI.island import modules as M
    w, eng = isl
    got = []
    w._acts.activity.connect(got.append)
    M.CLIPS.clear()
    QApplication.clipboard().setText("https://example.com/page")
    QTest.qWait(100)
    if not got:
        w._acts._clip()                                                        # (offscreen platforms may not report clipboard changes)
    assert got and got[-1]["title"] == "Copied" and got[-1]["sub"] == "Link"
    assert M.CLIPS[0] == "https://example.com/page"
    n = len(got)
    M.copy_text("again")                                                       # Jarvis copying something back is not announced
    QTest.qWait(80)
    w._acts._clip()                                                            # (also when the platform didn't report the change)
    assert len(got) == n


def test_charger_and_focus_moments(isl, monkeypatch):
    import psutil
    w, eng = isl
    got = []
    w._acts.activity.connect(got.append)
    class B:
        percent, power_plugged = 70, False
    monkeypatch.setattr(psutil, "sensors_battery", lambda: B)
    w._acts._battery()
    B.power_plugged = True
    w._acts._battery()
    assert got[-1]["title"] == "Charging" and got[-1]["value"] == "70%"
    F.start("focus", now=time.time() - 26 * 60)
    w._acts._focus()
    assert got[-1]["title"] == "Focus time is over"
