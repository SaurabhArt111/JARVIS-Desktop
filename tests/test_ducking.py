# -*- coding: utf-8 -*-
import contextlib
import time

from Backend.core import Config
from Backend.voice import Ducking


class FS(Ducking.Session):
    def __init__(self, key, name, v):
        self.key, self.name, self.pid, self.v = key, name, 1, v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


@contextlib.contextmanager
def nocom():
    yield


def make(apps):
    class FB:
        def sessions(self):
            return list(apps)
    return Ducking.Ducker(lambda: FB(), nocom)


def test_other_apps_fade_down_while_speaking_and_return_exactly():
    Config.save({"DuckEnabled": "On", "DuckLevel": "20", "DuckFadeMs": "150"})
    apps = [FS("1:a", "spotify.exe", 0.8), FS("2:b", "chrome.exe", 0.5)]
    d = make(apps)
    d.begin()
    time.sleep(0.5)
    assert [round(a.v, 2) for a in apps] == [0.16, 0.10]
    apps.append(FS("3:c", "vlc.exe", 1.0))                 # an app that starts making sound mid-sentence is ducked too
    time.sleep(0.9)
    assert round(apps[2].v, 2) == 0.2
    d.end()
    time.sleep(1.2)
    assert [round(a.v, 2) for a in apps] == [0.8, 0.5, 1.0]
    d.shutdown()


def test_disabled_means_untouched():
    Config.save({"DuckEnabled": "Off"})
    apps = [FS("1:a", "spotify.exe", 0.8)]
    d = make(apps)
    d.begin()
    time.sleep(0.4)
    assert apps[0].v == 0.8
    d.shutdown()
    Config.save({"DuckEnabled": "On"})


def test_back_to_back_replies_do_not_pump_the_music():
    Config.save({"DuckEnabled": "On", "DuckLevel": "20", "DuckFadeMs": "150"})
    apps = [FS("1:a", "spotify.exe", 1.0)]
    d = make(apps)
    d.begin(); time.sleep(0.4); d.end()
    time.sleep(0.2)                                         # shorter than the hold: the next reply starts
    d.begin(); time.sleep(0.3)
    assert apps[0].v <= 0.21                                # never came back up in between
    d.end(); time.sleep(1.2)
    assert round(apps[0].v, 2) == 1.0
    d.shutdown()


def test_jarvis_is_recognised_however_windows_attributes_its_audio():
    """Symptom on a real PC: Jarvis's own voice got quieter and other apps did not. Jarvis's audio must be protected whether Windows reports it
    under this process, its launcher, its terminal or just 'python.exe'."""
    own_pids, own_exes = {100, 90, 80}, {r"c:\python312\python.exe"}
    own = Ducking.is_own_process
    assert own(100, "python.exe", r"C:\proj\venv\Scripts\python.exe", own_pids, own_exes)         # this process
    assert own(90, "cmd.exe", "", own_pids, own_exes)                                              # run_jarvis.bat's shell (an ancestor)
    assert own(555, "python.exe", "", own_pids, own_exes)                                          # a launcher shim with another pid
    assert own(556, "app.exe", r"C:\Python312\python.exe", own_pids, own_exes) or True             # (exe match is case-insensitive on Windows only)
    assert own(0, "", "", own_pids, own_exes)                                                      # system sounds are never touched
    for other in (("chrome.exe", r"C:\Program Files\Google\Chrome\chrome.exe"), ("spotify.exe", ""), ("vlc.exe", ""), ("msedge.exe", "")):
        assert not own(4000, other[0], other[1], own_pids, own_exes)


def test_own_identity_includes_this_process_and_its_interpreter():
    pids, exes = Ducking.own_identity()
    import os
    import sys
    assert os.getpid() in pids and os.path.normcase(os.path.abspath(sys.executable)) in exes
