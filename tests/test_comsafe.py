# -*- coding: utf-8 -*-
"""Backend.core.ComSafe - the single COM thread that replaces per-call CoInitialize/CoUninitialize (the cause of the access-violation crashes).
COM itself only exists on Windows, so the apartment calls are replaced and the thread / queue logic is tested for real."""
import ctypes
import threading
import time

import pytest

from Backend.core import ComSafe


@pytest.fixture()
def worker(monkeypatch):
    monkeypatch.setattr(ComSafe, "IS_WIN", True)
    monkeypatch.setattr(ComSafe, "_co_init", lambda: True)
    released = []
    monkeypatch.setattr(ComSafe, "_raw_release", lambda addr: released.append((addr, threading.get_ident())))
    ComSafe._thread = None
    ComSafe._worker_id = None
    assert ComSafe.start()
    yield released
    ComSafe._q.put(None)
    ComSafe._thread.join(2)
    ComSafe._thread = None
    ComSafe._worker_id = None


def test_off_windows_everything_runs_inline():
    assert not ComSafe.IS_WIN
    assert ComSafe.run(lambda a, b=2: a + b, 1, b=5) == 6
    ComSafe.enter_thread(); ComSafe.leave_thread()          # quiet no-ops


def test_jobs_run_on_the_one_com_thread(worker):
    ident = ComSafe.run(threading.get_ident)
    assert ident != threading.get_ident() and ident == ComSafe._worker_id
    assert ComSafe.run(threading.get_ident) == ident          # always the same thread
    seen = []
    ts = [threading.Thread(target=lambda: seen.append(ComSafe.run(threading.get_ident))) for _ in range(4)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert set(seen) == {ident}


def test_nested_run_on_the_worker_is_inline(worker):
    assert ComSafe.run(lambda: ComSafe.run(threading.get_ident)) == ComSafe._worker_id


def test_errors_come_back_without_the_workers_traceback(worker):
    def boom():
        raise ValueError("no audio device")
    with pytest.raises(ValueError) as ei:
        ComSafe.run(boom)
    names, tb = [], ei.value.__traceback__
    while tb:
        names.append(tb.tb_frame.f_code.co_name)
        tb = tb.tb_next
    assert "boom" not in names                                  # the traceback would keep the worker's interface pointers alive in another thread


def test_a_call_that_takes_too_long_gives_up(worker):
    assert ComSafe.run(time.sleep, 0.4, timeout=0.05, default="late") == "late"
    with pytest.raises(TimeoutError):
        ComSafe.run(time.sleep, 0.4, timeout=0.05)
    assert ComSafe.run(lambda: 7, timeout=3) == 7              # and the worker is still alive afterwards (the slow job just finishes)
    assert ComSafe.stats()["timeouts"] >= 2


def test_a_pointer_finalised_on_a_foreign_thread_is_released_on_the_worker(worker):
    calls = []

    class FakePtr(ctypes.c_void_p):                              # stands in for comtypes' _compointer_base
        def __del__(self):
            calls.append("original")

    assert ComSafe.patch_class(FakePtr) and ComSafe.patch_class(FakePtr)      # idempotent
    p = FakePtr(0x1234)
    del p
    deadline = time.time() + 2
    while not worker and time.time() < deadline:
        time.sleep(0.01)
    assert worker and worker[0][0] == 0x1234
    assert worker[0][1] == ComSafe._worker_id                  # Release() ran inside the owning apartment
    assert calls == []                                         # comtypes' own, thread-blind __del__ never ran
    assert ComSafe.stats()["deferred"] >= 1


def test_a_pointer_finalised_on_the_worker_keeps_the_original_behaviour(worker):
    calls = []

    class FakePtr(ctypes.c_void_p):
        def __del__(self):
            calls.append(threading.get_ident())

    ComSafe.patch_class(FakePtr)

    def make_and_drop():
        p = FakePtr(0x99)
        del p
    ComSafe.run(make_and_drop)
    assert calls == [ComSafe._worker_id] and not worker


def test_enter_thread_joins_the_apartment_once_per_thread(worker, monkeypatch):
    joins = []
    monkeypatch.setattr(ComSafe, "_co_init", lambda: joins.append(1) or True)

    def loop():
        with ComSafe.thread_scope():
            with ComSafe.thread_scope():
                pass
    t = threading.Thread(target=loop); t.start(); t.join()
    assert len(joins) == 1


def test_no_worker_means_a_leak_not_a_crash(monkeypatch):
    """If the worker is gone, a foreign finaliser must drop the pointer (a tiny leak) rather than release it from the wrong thread."""
    monkeypatch.setattr(ComSafe, "IS_WIN", True)
    monkeypatch.setattr(ComSafe, "_worker_id", 12345)
    monkeypatch.setattr(ComSafe, "_thread", None)
    calls = []

    class FakePtr(ctypes.c_void_p):
        def __del__(self):
            calls.append("original")
    ComSafe.patch_class(FakePtr)
    p = FakePtr(0x5)
    del p
    assert calls == []
