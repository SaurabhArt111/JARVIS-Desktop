# -*- coding: utf-8 -*-
"""Terminals, Jarvis itself and the Windows folder are protected."""
import pytest

from Backend.core import Safety
from Backend.ai import Tools


@pytest.mark.parametrize("path,expected", [
    ("C:\\Windows\\System32\\cmd.exe", True), ("c:/windows/notepad.exe", True), ("%SystemRoot%\\system32", True), ("\\Windows\\foo", True),
    ("C:\\Users\\me\\Documents\\a.txt", False), ("D:\\Windows Files\\x", False), ("C:\\Windows.old\\x", False), ("C:\\Program Files\\App\\app.exe", False)])
def test_windows_folder_detection(path, expected):
    assert Safety.is_protected_path(path) is expected


@pytest.mark.parametrize("proc", ["WindowsTerminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe", "wt.exe", "OpenConsole.exe", "wsl.exe"])
def test_terminals_are_never_closed(proc):
    assert "terminal" in Safety.protected_reason(proc).lower()


def test_jarvis_itself_and_system_windows_are_protected():
    assert "Jarvis itself" in Safety.protected_reason("python.exe")
    assert Safety.protected_reason("explorer.exe", "C:\\Windows\\explorer.exe", "Shell_TrayWnd")        # the taskbar
    assert Safety.protected_reason("someapp.exe", "C:\\Windows\\System32\\someapp.exe")                 # unknown app inside System32


def test_normal_apps_and_harmless_builtins_can_be_closed():
    assert Safety.protected_reason("chrome.exe", "C:\\Program Files\\Google\\Chrome\\chrome.exe") is None
    assert Safety.protected_reason("notepad.exe", "C:\\Windows\\System32\\notepad.exe") is None
    assert Safety.protected_reason("explorer.exe", "C:\\Windows\\explorer.exe", "CabinetWClass") is None   # a File Explorer folder window


def test_typing_into_a_terminal_is_refused():
    assert Safety.typing_blocked_reason("WindowsTerminal.exe")
    assert Safety.typing_blocked_reason("notepad.exe") is None


@pytest.mark.parametrize("name", ["terminal", "cmd", "powershell", "command prompt", "Windows Terminal", "console"])
def test_the_close_tool_refuses_terminals_by_name(name):
    out = Tools.execute("close", {"app": name}, object())
    assert not out.ok and "BLOCKED" in out.to_model() and out.result.kind == "blocked"


def test_the_open_tool_refuses_paths_inside_windows():
    out = Tools.execute("open", {"target": "C:\\Windows\\System32\\drivers\\etc\\hosts"}, object())
    assert not out.ok and out.result.kind == "blocked"


def test_find_file_never_returns_windows_paths():
    from Backend.system import Automation
    assert Automation.find_file("C:\\Windows\\System32\\cmd.exe") is None
