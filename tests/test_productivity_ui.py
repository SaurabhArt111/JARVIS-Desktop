# -*- coding: utf-8 -*-
"""The Productivity page: every tab builds, items can be added, edited, deleted (with undo), restored and removed for good."""
import datetime as dt

import pytest
from PyQt5.QtWidgets import QDialog, QLineEdit, QMessageBox, QPushButton

from Backend.productivity import Notes, Scheduler as S, Tasks
from Frontend.GUI.pages import productivity as P


@pytest.fixture()
def page(tmp_path, monkeypatch, qtbot=None):
    monkeypatch.setattr(S, "REMINDERS_PATH", tmp_path / "reminders.json")
    monkeypatch.setattr(Tasks, "PATH", tmp_path / "tasks.json")
    monkeypatch.setattr(Notes, "PATH", tmp_path / "notes.json")
    monkeypatch.setattr(Notes, "LEGACY", tmp_path / "notes.txt")

    class E:
        pass
    e = E()
    e.scheduler = S.Scheduler(lambda ev: None)
    pg = P.ProductivityPage(e)
    pg.resize(1000, 700)
    pg.show()
    toasts = []
    pg.toast.connect(lambda *a: toasts.append(a))
    pg.toasts = toasts
    yield pg
    pg.hide()
    e.scheduler.shutdown()


def fields(pg):
    return {e.placeholderText(): e for e in pg.panes[pg.tab][0].findChildren(QLineEdit)}


def rows(pg):
    return pg.panes[pg.tab][0].findChildren(P.Row)


def titles(pg):
    return [r.title.text() for r in rows(pg)]


def click(pg, row, tip_part):
    b = next(b for b in row.btns if tip_part in b.toolTip())
    b.click()


def test_every_tab_builds_when_empty_and_when_full(page):
    page.sched.add_reminder(dt.datetime.now() + dt.timedelta(hours=1), "stretch", repeat="daily")
    Tasks.add("write", dt.date.today(), "details", "high", "Work")
    Notes.add("hello\nworld")
    page.sched.add_timer(300, "tea")
    for k, _, _ in P.TABS:
        page.show_tab(k)
        assert page.stack.currentWidget() is page.panes[k][0]
    page.show_tab("trash")
    assert "The Trash is empty" in [l.text() for l in page.panes["trash"][0].findChildren(P.QLabel)]


def test_add_a_task_with_natural_language_and_validate_the_date(page):
    page.show_tab("tasks")
    f = fields(page)
    f["Add a task…  (press Enter)"].setText("Call the bank")
    f["Due: tomorrow, fri 5 pm, 2026-12-01"].setText("tomorrow")
    f["Add a task…  (press Enter)"].returnPressed.emit()
    t = Tasks.all_tasks()[0]
    assert t["title"] == "Call the bank" and t["due"] == (dt.date.today() + dt.timedelta(days=1)).isoformat()
    assert "Call the bank" in titles(page)
    f = fields(page)
    f["Add a task…  (press Enter)"].setText("Bad one")
    f["Due: tomorrow, fri 5 pm, 2026-12-01"].setText("when the moon is full")
    f["Add a task…  (press Enter)"].returnPressed.emit()
    assert len(Tasks.all_tasks()) == 1 and page.toasts and page.toasts[-1][0] == "warn"


def test_tick_delete_undo_restore_and_purge_a_task(page, monkeypatch):
    t = Tasks.add("Buy milk", dt.date.today())
    page.show_tab("tasks")
    row = next(r for r in rows(page) if r.title.text() == "Buy milk")
    row.check.click()
    assert Tasks.get(t["id"])["status"] == "done"
    page.filters["tasks"] = "all"; page._changed()
    row = next(r for r in rows(page) if r.title.text() == "Buy milk")
    click(page, row, "Delete")
    assert Tasks.get(t["id"])["deleted"] and "Buy milk" not in titles(page)
    assert page.undo.isVisible() and "Buy milk" in page.undo.text.text()
    page.undo.btn.click()                                                       # undo brings it back
    assert "deleted" not in Tasks.get(t["id"]) and "Buy milk" in titles(page)
    row = next(r for r in rows(page) if r.title.text() == "Buy milk")
    click(page, row, "Delete")
    page.show_tab("trash")
    assert titles(page) == ["Buy milk"]
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    click(page, rows(page)[0], "Delete forever")
    assert Tasks.get(t["id"]) is not None                                        # "No" keeps it
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    click(page, rows(page)[0], "Delete forever")
    assert Tasks.get(t["id"]) is None and titles(page) == []


def test_restore_from_the_trash(page):
    n = Notes.add("keep me")
    Notes.delete(n["id"])
    page.show_tab("trash")
    click(page, rows(page)[0], "Restore")
    assert "deleted" not in Notes.get(n["id"])


def test_edit_a_reminder_through_the_dialog(page, monkeypatch):
    r = page.sched.add_reminder(dt.datetime.now() + dt.timedelta(hours=3), "dentist")
    page.show_tab("reminders")

    def fake_exec(self):
        self.w["text"].setText("dentist at the clinic")
        self.w["when"].setText("tomorrow 9 am")
        self.w["repeat"].setCurrentIndex(self.w["repeat"].findData("weekly"))
        assert self.validator(self) == ""
        return QDialog.Accepted
    monkeypatch.setattr(P.EditDialog, "exec_", fake_exec)
    click(page, rows(page)[0], "Edit")
    r2 = page.sched.get_reminder(r["id"])
    assert r2["text"] == "dentist at the clinic" and r2["repeat"] == "weekly" and r2["when"][11:16] == "09:00" and r2["history"]


def test_edit_dialog_rejects_bad_input(page, monkeypatch):
    t = Tasks.add("x")
    page.show_tab("tasks")
    seen = {}

    def fake_exec(self):
        self.w["due"].setText("never ever")
        seen["msg"] = self.validator(self)
        return QDialog.Rejected
    monkeypatch.setattr(P.EditDialog, "exec_", fake_exec)
    click(page, rows(page)[0], "Edit")
    assert "understand" in seen["msg"] and Tasks.get(t["id"])["due"] == ""


def test_timers_tab_adds_counts_down_and_stops(page):
    page.show_tab("timers")
    f = fields(page)
    f["How long: 10 minutes, 1 h 30 m, 45 s"].setText("2 minutes")
    f["Name (optional)"].setText("eggs")
    f["How long: 10 minutes, 1 h 30 m, 45 s"].returnPressed.emit()
    ts = page.sched.active_timers()
    assert len(ts) == 1 and ts[0]["label"] == "eggs" and 115 <= ts[0]["seconds"] <= 120
    assert page._timer_labels[ts[0]["id"]].text() in ("02:00", "01:59")
    page._tick_timers()
    click(page, rows(page)[0], "Stop")
    assert page.sched.active_timers() == []


def test_notes_search_and_pin_order(page):
    a, b = Notes.add("alpha idea"), Notes.add("beta plan")
    Notes.set_pinned(a["id"], True)
    page.show_tab("notes")
    assert titles(page) == ["alpha idea", "beta plan"]
    fields(page)["Search notes"].setText("beta")
    assert titles(page) == ["beta plan"]


def test_the_page_notices_changes_made_by_voice_or_the_ai(page):
    page.show_tab("tasks")
    assert titles(page) == []
    Tasks.add("added by the AI")
    page.refresh()
    assert "added by the AI" in titles(page)
    page.refresh()                                                              # unchanged data: no rebuild needed
    assert page.sub.text().startswith("1 open task")


def test_schedule_shows_repeats_and_hides_past_unfinished_tasks_from_the_days(page):
    page.sched.add_reminder(dt.datetime.now() + dt.timedelta(minutes=5), "daily thing", repeat="daily")
    Tasks.add("late", dt.date.today() - dt.timedelta(days=1))
    page.week_start = page._monday(dt.date.today())
    page.show_tab("schedule")
    ts = titles(page)
    assert ts.count("late") <= 1 and "daily thing" in ts
