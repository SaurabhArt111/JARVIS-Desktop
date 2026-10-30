# -*- coding: utf-8 -*-
"""Reminders (repeat, edit, trash), tasks, notes (trash), timers that survive a restart, and the agenda that combines them."""
import datetime as dt
import time

import pytest

from Backend.productivity import Agenda, Notes, Scheduler as S, Tasks
from Backend.ai import Tools


@pytest.fixture()
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "REMINDERS_PATH", tmp_path / "reminders.json")
    monkeypatch.setattr(Tasks, "PATH", tmp_path / "tasks.json")
    monkeypatch.setattr(Notes, "PATH", tmp_path / "notes.json")
    monkeypatch.setattr(Notes, "LEGACY", tmp_path / "notes.txt")
    events = []
    sch = S.Scheduler(events.append)
    sch.events = events
    yield sch
    sch.shutdown()


D = dt.datetime


# ------------------------------------------------------------------------------------------------ repeat rules
def test_next_occurrence_rules():
    base = D(2026, 11, 2, 9, 0)                                                    # a Monday
    assert S.next_occurrence(base, "daily", D(2026, 11, 2, 12, 0)) == D(2026, 11, 3, 9, 0)
    assert S.next_occurrence(base, "weekly", D(2026, 11, 2, 12, 0)) == D(2026, 11, 9, 9, 0)
    assert S.next_occurrence(D(2026, 11, 6, 9, 0), "weekdays", D(2026, 11, 6, 10, 0)) == D(2026, 11, 9, 9, 0)      # Friday -> Monday
    assert S.next_occurrence(D(2026, 1, 31, 8, 0), "monthly", D(2026, 1, 31, 9, 0)) == D(2026, 2, 28, 8, 0)       # short month
    assert S.next_occurrence(D(2026, 1, 31, 8, 0), "monthly", D(2026, 2, 28, 9, 0), anchor_day=31) == D(2026, 3, 31, 8, 0)   # back on the 31st
    assert S.next_occurrence(base, "", base) is None and S.next_occurrence(base, "bogus", base) is None
    assert S.next_occurrence(base, "daily", D(2026, 12, 25)) > D(2026, 12, 25)                                      # catches up after a long absence


def test_repeat_words_are_understood():
    assert [S.clean_repeat(x) for x in ("every day", "Daily", "weekday", "every week", "monthly", "never", "", "gibberish")] == ["daily", "daily", "weekdays", "weekly", "monthly", "", "", ""]


def test_occurrences_expand_a_repeating_reminder():
    r = {"when": "2026-11-02T09:00", "repeat": "daily"}
    days = S.occurrences(r, D(2026, 11, 3), D(2026, 11, 6))
    assert [d.day for d in days] == [3, 4, 5]
    assert S.occurrences({"when": "2026-11-02T09:00"}, D(2026, 11, 3), D(2026, 11, 6)) == []


# ------------------------------------------------------------------------------------------------ reminders
def test_edit_a_reminder_in_one_step_and_keep_the_history(box):
    r = box.add_reminder(D.now() + dt.timedelta(hours=1), "call mum")
    new_when = D.now() + dt.timedelta(days=1)
    r2 = box.update_reminder(r["id"], text="call mum about Sunday", when=new_when, repeat="weekly")
    assert r2["text"] == "call mum about Sunday" and r2["repeat"] == "weekly" and r2["when"] == new_when.isoformat(timespec="minutes")
    assert r2["history"][0]["text"] == "call mum"
    assert box.update_reminder(r["id"], repeat="")["id"] == r["id"] and "repeat" not in box.get_reminder(r["id"])


def test_delete_restore_and_purge_rules(box):
    r = box.add_reminder(D.now() + dt.timedelta(hours=1), "dentist")
    assert box.delete_reminder(r["id"])["deleted"]
    assert r["id"] not in [x["id"] for x in box.upcoming()] and r["id"] not in [x["id"] for x in box.all_reminders()]
    assert [x["id"] for x in box.trash()] == [r["id"]] and r["id"] in [x["id"] for x in box.all_reminders(include_deleted=True)]
    assert box.restore_reminder(r["id"]) and r["id"] in [x["id"] for x in box.upcoming()]
    assert box.purge_reminder(r["id"]) is False                                    # only something in the trash can be removed for good
    box.delete_reminder(r["id"])
    assert box.purge_reminder(r["id"]) is True and box.get_reminder(r["id"]) is None


def test_a_deleted_reminder_never_fires(box):
    r = box.add_reminder(D.now() - dt.timedelta(minutes=5), "should not ring")
    box.delete_reminder(r["id"])
    assert box.check_reminders() == [] and not [e for e in box.events if e["type"] == "reminder"]
    box.restore_reminder(r["id"])
    assert [x["id"] for x in box.check_reminders()] == [r["id"]] and box.get_reminder(r["id"])["done"]


def test_a_repeating_reminder_fires_and_moves_to_its_next_time(box):
    when = D.now().replace(second=0, microsecond=0) - dt.timedelta(minutes=2)
    r = box.add_reminder(when, "stand up", repeat="daily")
    fired = box.check_reminders()
    assert len(fired) == 1 and box.events[-1]["repeat"] == "daily"
    r2 = box.get_reminder(r["id"])
    assert not r2["done"] and dt.datetime.fromisoformat(r2["when"]) > D.now() and r2["last_fired"] == when.isoformat(timespec="minutes")
    assert box.check_reminders() == []                                             # not again until tomorrow
    box.mark_done(r["id"])                                                         # "done" on a repeating one = skip to the next time
    assert not box.get_reminder(r["id"])["done"] and box.get_reminder(r["id"])["when"] > r2["when"]


# ------------------------------------------------------------------------------------------------ timers
def test_running_timers_survive_a_restart_and_can_be_edited(box):
    t = box.add_timer(600, "pasta")
    again = S.Scheduler(lambda e: None)
    try:
        assert [x["label"] for x in again.active_timers()] == ["pasta"]
        upd = again.update_timer(t["id"], label="pizza", seconds_left=1200)
        assert upd["label"] == "pizza" and 1190 < upd["ends"] - time.time() <= 1200
        assert again.update_timer("nope", label="x") is None
        again.stop_timer(t["id"])
    finally:
        again.shutdown()
    third = S.Scheduler(lambda e: None)
    try:
        assert third.active_timers() == []
    finally:
        third.shutdown()


def test_timers_that_ran_out_while_closed_are_dropped(box, tmp_path):
    S.TIMERS_PATH.write_text('[{"id":"old","label":"x","seconds":5,"ends":%f}]' % (time.time() - 100))
    other = S.Scheduler(lambda e: None)
    try:
        assert other.active_timers() == []
    finally:
        other.shutdown()


# ------------------------------------------------------------------------------------------------ notes
def test_notes_trash_pin_and_search(box):
    a, b = Notes.add("buy oat milk"), Notes.add("wifi password is on the fridge")
    assert Notes.set_pinned(a["id"], True)["pinned"] and "pinned" not in Notes.set_pinned(a["id"], False)
    Notes.delete(b["id"])
    assert [n["id"] for n in Notes.all_notes()] == [a["id"]] and [n["id"] for n in Notes.trash()] == [b["id"]]
    assert Notes.find("wifi password") == [] and Notes.latest(5)[0]["id"] == a["id"]
    assert Notes.purge(a["id"]) is False                                           # not in the trash: refused
    Notes.restore(b["id"])
    assert Notes.find("wifi password")[0]["id"] == b["id"]
    Notes.delete(b["id"])
    assert Notes.purge(b["id"]) is True and Notes.get(b["id"]) is None


# ------------------------------------------------------------------------------------------------ tasks
def test_task_lifecycle(box):
    today = dt.date.today()
    a = Tasks.add("Write report", today + dt.timedelta(days=2), "chapter 3", "high", "Work")
    b = Tasks.add("Buy milk", today - dt.timedelta(days=1))
    c = Tasks.add("Someday maybe")
    assert [t["id"] for t in Tasks.open_tasks()] == [b["id"], a["id"], c["id"]]                   # by due date, undated last
    assert [t["id"] for t in Tasks.overdue()] == [b["id"]] and Tasks.counts() == {"open": 3, "overdue": 1, "today": 0, "done": 0}
    assert Tasks.lists() == ["Work"]
    t = Tasks.update(a["id"], title="Write the report", due="", priority="low")
    assert t["title"] == "Write the report" and t["due"] == "" and t["priority"] == "low" and t["history"][0]["title"] == "Write report"
    Tasks.update(a["id"], due=D(2026, 12, 1, 15, 30))
    assert Tasks.get(a["id"])["due"] == "2026-12-01T15:30"
    Tasks.set_done(b["id"])
    assert Tasks.counts()["done"] == 1 and b["id"] not in [t["id"] for t in Tasks.open_tasks()]
    Tasks.set_done(b["id"], False)
    assert Tasks.get(b["id"])["status"] == "open" and "done_at" not in Tasks.get(b["id"])
    assert Tasks.find("report")[0]["id"] == a["id"] and Tasks.find("zzz") == []
    with pytest.raises(ValueError):
        Tasks.add("   ")
    with pytest.raises(ValueError):
        Tasks.update(a["id"], due="next tuesday")                                    # the backend takes ISO dates; wording is the tool's job


def test_task_trash(box):
    t = Tasks.add("temporary")
    Tasks.delete(t["id"])
    assert Tasks.all_tasks() == [] and [x["id"] for x in Tasks.trash()] == [t["id"]] and Tasks.counts()["open"] == 0
    assert Tasks.restore(t["id"]) and len(Tasks.all_tasks()) == 1
    assert Tasks.purge(t["id"]) is False
    Tasks.delete(t["id"])
    assert Tasks.purge(t["id"]) is True and Tasks.get(t["id"]) is None


def test_corrupt_task_file_is_kept_aside_not_lost(box, tmp_path):
    (tmp_path / "tasks.json").write_text("{not json")
    assert Tasks.all_tasks() == []
    assert list(tmp_path.glob("tasks.json.corrupt-*"))


# ------------------------------------------------------------------------------------------------ agenda
def test_agenda_merges_reminders_tasks_and_timers(box):
    today = dt.date.today()
    tomorrow = today + dt.timedelta(days=1)
    box.add_reminder(D.combine(tomorrow, dt.time(9, 0)), "stand-up", repeat="daily")
    box.add_reminder(D.combine(tomorrow, dt.time(14, 0)), "dentist")
    Tasks.add("Pay rent", tomorrow, priority="high")
    Tasks.add("Timed task", D.combine(tomorrow, dt.time(11, 0)))
    Tasks.add("Late one", today - dt.timedelta(days=3))
    box.add_timer(3600, "oven")
    day = Agenda.day(box, tomorrow)
    assert [(e["kind"], e["title"]) for e in day] == [("task", "Pay rent"), ("reminder", "stand-up"), ("task", "Timed task"), ("reminder", "dentist")]       # all-day first
    assert day[0]["all_day"] and not day[1]["all_day"]
    wk = Agenda.week(box, today)
    assert len(wk) == 7 and [e["title"] for e in wk[tomorrow + dt.timedelta(days=1)]] == ["stand-up"]                # the repeat shows up on later days
    assert [e["title"] for e in Agenda.overdue(box)] == ["Late one"]
    summary = Agenda.summary(box, D.combine(tomorrow, dt.time(8, 0)))
    assert "stand-up" in summary and "overdue task: Late one" in summary


def test_agenda_hides_cancelled_deleted_and_finished(box):
    tomorrow = dt.date.today() + dt.timedelta(days=1)
    a = box.add_reminder(D.combine(tomorrow, dt.time(9, 0)), "a")
    b = box.add_reminder(D.combine(tomorrow, dt.time(10, 0)), "b")
    c = box.add_reminder(D.combine(tomorrow, dt.time(11, 0)), "c")
    box.cancel(a["id"]); box.delete_reminder(b["id"])
    t = Tasks.add("done task", tomorrow); Tasks.set_done(t["id"])
    assert [e["title"] for e in Agenda.day(box, tomorrow)] == ["done task", "c"]
    assert [e["title"] for e in Agenda.day(box, tomorrow, include_done=False)] == ["c"]


# ------------------------------------------------------------------------------------------------ the AI's tools
class Ctx:
    def __init__(self, sch):
        self.scheduler = sch


def run(box, name, **args):
    return Tools.execute(name, args, Ctx(box))


def test_task_tool_adds_lists_completes_and_never_deletes(box):
    r = run(box, "task", action="add", title="Call the bank", due="tomorrow", priority="high", list="Home")
    assert r.ok and "Call the bank" in r.text
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    assert Tasks.all_tasks()[0]["due"] == tomorrow and Tasks.all_tasks()[0]["priority"] == "high"
    assert "already" in run(box, "task", action="add", title="call the bank", due="tomorrow").text                    # no duplicates when the AI retries
    assert "Call the bank" in run(box, "task", action="list", filter="tomorrow").text
    assert run(box, "task", action="done", query="bank").ok and Tasks.all_tasks()[0]["status"] == "done"
    assert run(box, "task", action="reopen", query="bank").ok
    assert run(box, "task", action="update", query="bank", due="2026-12-24T10:00", title="Call the bank about the loan").ok
    assert Tasks.all_tasks()[0]["due"] == "2026-12-24T10:00"
    d = run(box, "task", action="delete", query="bank")
    assert not d.ok and "Productivity page" in d.text and len(Tasks.all_tasks()) == 1
    assert not run(box, "task", action="add", title="x", due="whenever the moon is full").ok


def test_reminder_tool_with_repeat_and_agenda_tool(box):
    r = run(box, "reminder", action="add", text="take vitamins", when="tomorrow at 8 am", repeat="daily")
    assert r.ok and "repeating every day" in r.text
    item = box.upcoming()[0]
    assert item["repeat"] == "daily"
    assert run(box, "reminder", action="update", id=item["id"], repeat="weekdays").ok and box.get_reminder(item["id"])["repeat"] == "weekdays"
    a = run(box, "agenda", day="tomorrow")
    assert a.ok and "take vitamins" in a.text and "repeats weekdays" in a.text
    assert "nothing scheduled" in run(box, "agenda", day="today").text


def test_pages_for_the_new_screens_can_be_opened_by_voice(box):
    for word, key in (("tasks", "productivity"), ("reminders", "productivity"), ("local ai", "localai"), ("add-ons", "localai")):
        out = Tools.execute("jarvis", {"action": "goto_page", "value": word}, Ctx(box))
        assert out.ok and out.result.extra["goto"] == key
    assert Tools.needs_tool("what are my tasks for today") and Tools.needs_tool("what's on my schedule")
