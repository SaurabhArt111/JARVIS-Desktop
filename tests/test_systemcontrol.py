import gc

from Backend.core import ComSafe
from Backend.system import SystemControl as SC


def test_com_scope_joins_the_shared_apartment_and_never_uninitialises(monkeypatch):
    """The old CoInitialize/CoUninitialize pair around every call is what produced the access violations: now a thread joins the one
    long-lived multithreaded apartment (kept alive by the COM worker) and leaves it alone."""
    calls = []
    monkeypatch.setattr(ComSafe, "IS_WIN", True)
    monkeypatch.setattr(ComSafe, "start", lambda: calls.append("start") or True)
    monkeypatch.setattr(ComSafe, "_co_init", lambda: calls.append("join") or True)
    monkeypatch.setattr(ComSafe._local, "joined", False, raising=False)
    collected = []
    real_collect = gc.collect
    monkeypatch.setattr(gc, "collect", lambda *a: collected.append(a) or real_collect(*a))

    with SC._com():
        calls.append("body")
    with SC._com():                                      # a second loop on the same thread does not join again
        calls.append("body2")

    assert calls == ["start", "join", "body", "start", "body2"]
    assert collected and all(a == (1,) for a in collected)     # only young garbage is collected - never a full, process-wide collection
