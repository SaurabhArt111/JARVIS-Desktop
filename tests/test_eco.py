# -*- coding: utf-8 -*-
import gc

import pytest
from PyQt5.QtCore import QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QWidget

from Backend.core import Config, Eco


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_background_only_when_everything_is_quiet():
    assert Eco.should_be_background(False, False, False, 30)
    assert not Eco.should_be_background(True, False, False, 30)                  # a window is open
    assert not Eco.should_be_background(False, True, False, 30)                  # the island is showing something
    assert not Eco.should_be_background(False, False, True, 30)                  # listening / thinking / speaking
    assert not Eco.should_be_background(False, False, False, 5)                  # not quiet for long enough yet


def test_memory_and_power_calls_never_raise_off_windows():
    assert Eco.trim_memory() in (True, False)
    assert Eco.set_background(True) in (True, False) and Eco.is_background()
    Eco.set_background(False)
    assert not Eco.is_background()
    assert Eco.set_priority(True) in (True, False)
    Eco.gentle_start(0.01)


def test_gc_is_tuned_once_and_can_be_restored():
    old = gc.get_threshold()
    try:
        Eco._state["tuned"] = False
        Eco.tune_gc()
        assert gc.get_threshold()[0] == 20000
        gc.set_threshold(1234, 5, 5); Eco.tune_gc()
        assert gc.get_threshold()[0] == 1234                                        # second call changes nothing
    finally:
        gc.set_threshold(*old); gc.unfreeze(); Eco._state["tuned"] = False


def test_timers_run_only_while_the_widget_is_visible(app):
    from Frontend.GUI.idle import gate
    w = QWidget()
    t = QTimer(w); hits = []
    t.timeout.connect(lambda: hits.append(1)); t.start(10)
    gate(w, t)
    assert not t.isActive()                                                         # not shown yet: no wake-ups
    QTest.qWait(60); assert not hits
    w.show(); QTest.qWait(80)
    assert t.isActive() and hits
    w.hide(); n = len(hits)
    assert not t.isActive()
    QTest.qWait(60); assert len(hits) == n
    w.show(); assert t.isActive()
    w.close()


def test_children_stop_with_their_parent_and_a_timer_that_was_off_stays_off(app):
    from Frontend.GUI.idle import gate
    parent = QWidget(); child = QWidget(parent)
    on, off = QTimer(child), QTimer(child)
    on.start(20)
    gate(child, on, off)
    parent.show(); QTest.qWait(20)
    assert on.isActive() and not off.isActive()
    parent.hide()
    assert not on.isActive()
    parent.show()
    assert on.isActive() and not off.isActive()
    parent.close()


def test_gate_runs_on_show_callback(app):
    from Frontend.GUI.idle import gate
    w = QWidget(); calls = []
    gate(w, QTimer(w), on_show=lambda: calls.append(1))
    w.show(); w.hide(); w.show()
    assert len(calls) == 2
    w.close()


def test_governor_goes_to_the_background_after_a_quiet_spell_and_back_on_activity(app, monkeypatch):
    from Frontend.GUI.ecogov import EcoGovernor
    calls = []
    monkeypatch.setattr(Eco, "set_background", lambda on: calls.append(("bg", on)))
    monkeypatch.setattr(Eco, "trim_memory", lambda: calls.append(("trim",)))
    monkeypatch.setattr(Config, "flag", lambda k, d=False: True if k == "EcoMode" else d)
    state = {"win": False, "isl": False, "eng": False}
    g = EcoGovernor(lambda: state["win"], lambda: state["isl"], lambda: state["eng"], tick_s=4, after_s=20)
    for _ in range(4):
        g.tick()
    assert not g.background                                                         # only 16 s quiet so far
    g.tick(); g.tick()
    assert g.background and ("bg", True) in calls and ("trim",) in calls
    state["eng"] = True                                                              # the wake word was heard
    g.wake()
    assert not g.background and calls[-1] == ("bg", False)
    state["eng"] = False
    for _ in range(3):
        g.tick()
    assert not g.background and g.idle_s == 12                                       # the quiet spell starts over


def test_governor_trims_again_every_ten_minutes_and_respects_the_switch(app, monkeypatch):
    from Frontend.GUI.ecogov import EcoGovernor, TRIM_EVERY_S
    trims = []
    monkeypatch.setattr(Eco, "set_background", lambda on: None)
    monkeypatch.setattr(Eco, "trim_memory", lambda: trims.append(1))
    flag = {"on": True}
    monkeypatch.setattr(Config, "flag", lambda k, d=False: flag["on"] if k == "EcoMode" else d)
    g = EcoGovernor(lambda: False, lambda: False, lambda: False, tick_s=4, after_s=8)
    for _ in range(3):
        g.tick()
    assert g.background and len(trims) == 1
    for _ in range(TRIM_EVERY_S // 4):
        g.tick()
    assert len(trims) == 2
    flag["on"] = False                                                               # "Save power and RAM" switched off
    g.tick()
    assert not g.background


def test_a_failing_probe_counts_as_busy(app, monkeypatch):
    from Frontend.GUI.ecogov import EcoGovernor
    monkeypatch.setattr(Eco, "set_background", lambda on: None)
    monkeypatch.setattr(Config, "flag", lambda k, d=False: True)
    def boom():
        raise RuntimeError("x")
    g = EcoGovernor(boom, lambda: False, lambda: False, tick_s=4, after_s=4)
    for _ in range(5):
        g.tick()
    assert not g.background
