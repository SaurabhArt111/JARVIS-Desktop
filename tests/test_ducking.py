# -*- coding: utf-8 -*-
import contextlib
import time

from Backend import Config, Ducking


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
