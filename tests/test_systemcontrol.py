import gc
import sys
import types

import pytest

from Backend import SystemControl as SC


def test_com_scope_does_not_force_process_wide_collection(monkeypatch):
    calls = []
    comtypes = types.ModuleType("comtypes")
    comtypes.CoInitialize = lambda: calls.append("initialize")
    comtypes.CoUninitialize = lambda: calls.append("uninitialize")
    monkeypatch.setitem(sys.modules, "comtypes", comtypes)
    monkeypatch.setattr(SC, "IS_WIN", True)

    def unexpected_collection():
        pytest.fail("COM scope must not collect interfaces owned by other threads")

    monkeypatch.setattr(gc, "collect", unexpected_collection)
    with SC._com():
        calls.append("body")

    assert calls == ["initialize", "body", "uninitialize"]
