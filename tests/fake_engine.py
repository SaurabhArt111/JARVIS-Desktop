# -*- coding: utf-8 -*-
"""A stand-in for Backend.core.Engine with just the signals / attributes the Dynamic Island uses (for tests and screenshots)."""
from PyQt5.QtCore import QObject, pyqtSignal

from Backend.integrations.NowPlaying import Track


class FakeEngine(QObject):
    stateChanged = pyqtSignal(str)
    levelChanged = pyqtSignal(float)
    userSaid = pyqtSignal(str, str)
    assistantSaid = pyqtSignal(object)
    thinkingText = pyqtSignal(str)
    event = pyqtSignal(dict)
    nowPlaying = pyqtSignal(object)
    mutedChanged = pyqtSignal(bool)
    imageEvent = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.state, self.muted, self.speak_replies = "idle", False, False
        self.track = Track()
        self.submitted, self.cancelled = [], 0

    def submit(self, text, source="text", echo=True):
        self.submitted.append((text, source))

    def cancel(self):
        self.cancelled += 1

    def set_island_voice(self, on):
        from Backend.core import Config
        Config.save({"IslandSpeak": "On" if on else "Off"})
        if on:
            self.muted = False
        self.mutedChanged.emit(self.muted)

    def set_state(self, s):
        self.state = s
        self.stateChanged.emit(s)
