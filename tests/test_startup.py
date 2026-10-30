# -*- coding: utf-8 -*-
import contextlib
import sys
import types

import pytest

from Backend.core import Config, Startup


class FakeReg:
    """A tiny in-memory stand-in for winreg (HKCU only)."""
    HKEY_CURRENT_USER = "HKCU"
    KEY_READ = KEY_SET_VALUE = 1
    REG_SZ, REG_BINARY = 1, 3

    def __init__(self):
        self.keys = {}

    @contextlib.contextmanager
    def _open(self, root, path, create=False):
        if path not in self.keys:
            if not create:
                raise FileNotFoundError(path)
            self.keys[path] = {}
        yield (path, self.keys[path])

    def OpenKey(self, root, path, res=0, access=1):
        return self._open(root, path)

    def CreateKey(self, root, path):
        return self._open(root, path, create=True)

    def QueryValueEx(self, k, name):
        vals = k[1]
        if name not in vals:
            raise FileNotFoundError(name)
        return vals[name], 1

    def SetValueEx(self, k, name, _r, typ, value):
        k[1][name] = value

    def DeleteValue(self, k, name):
        if name not in k[1]:
            raise FileNotFoundError(name)
        del k[1][name]


@pytest.fixture()
def reg(monkeypatch):
    r = FakeReg()
    monkeypatch.setattr(Startup, "_winreg", lambda: r)
    monkeypatch.setattr(Startup, "IS_WIN", True)
    saved = {}
    monkeypatch.setattr(Config, "save", lambda d: saved.update(d))
    monkeypatch.setattr(Config, "flag", lambda k, d=False: (saved.get(k, "On" if d else "Off") == "On"))
    return r, saved


def test_the_command_starts_quietly_from_the_right_place():
    cmd = Startup.command()
    assert cmd.endswith(" --startup") and "main.py" in cmd and cmd.startswith('"')


def test_frozen_exe_registers_itself(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\Jarvis\Jarvis.exe")
    assert Startup.command() == r'"C:\Apps\Jarvis\Jarvis.exe" --startup'


def test_enable_and_disable_only_touch_the_jarvis_value(reg):
    r, saved = reg
    r.keys[Startup.RUN_KEY] = {"Other": "other.exe"}
    ok, _ = Startup.set_enabled(True)
    assert ok and Startup.registered() == Startup.command() and Startup.is_enabled() and saved["StartWithWindows"] == "On"
    ok, _ = Startup.set_enabled(False)
    assert ok and Startup.registered() == "" and not Startup.is_enabled() and saved["StartWithWindows"] == "Off"
    assert r.keys[Startup.RUN_KEY] == {"Other": "other.exe"}                    # somebody else's entry is left alone


def test_disabling_when_nothing_is_registered_is_fine(reg):
    assert Startup.disable()[0] is True


def test_task_manager_switch_off_is_respected_and_undone_by_enabling(reg):
    r, _ = reg
    Startup.enable()
    r.keys[Startup.APPROVED_KEY] = {Startup.VALUE: bytes([3]) + bytes(11)}       # user turned it off in Task Manager
    assert Startup.registered() and not Startup.is_enabled()
    Startup.enable()
    assert Startup.is_enabled()


def test_sync_follows_the_setting_and_repairs_a_moved_install(reg):
    r, saved = reg
    saved["StartWithWindows"] = "On"
    r.keys[Startup.RUN_KEY] = {Startup.VALUE: '"D:\\old\\pythonw.exe" "D:\\old\\main.py" --startup'}
    Startup.sync()
    assert Startup.registered() == Startup.command()                            # pointed at the old folder: repaired
    saved["StartWithWindows"] = "Off"
    Startup.sync()
    assert Startup.registered() == ""


def test_not_windows_is_a_polite_no(monkeypatch):
    monkeypatch.setattr(Startup, "_winreg", lambda: None)
    ok, msg = Startup.enable()
    assert not ok and "Windows" in msg
    assert Startup.registered() == "" and Startup.wait_for_desktop() in (True, False)


def test_main_and_settings_and_voice_are_wired():
    import inspect
    from Backend.ai import Tools
    src = open("main.py", encoding="utf-8").read()
    assert "--startup" in src and "Startup.wait_for_desktop" in src and "_sync_startup" in src
    assert "StartWithWindows" in open("Frontend/GUI/pages/settings.py", encoding="utf-8").read()
    assert "startup_on" in inspect.getsource(Tools.t_jarvis)
    assert Config.DEFAULTS["StartWithWindows"] == "On"
