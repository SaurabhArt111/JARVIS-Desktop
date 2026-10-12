# -*- coding: utf-8 -*-
"""CHAT page: conversation, suggestion chips, text + voice input."""
import datetime

from PyQt5.QtCore import Qt, QRectF, pyqtSignal
from PyQt5.QtGui import QPainter, QPen
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from Backend import Chatbot, Config
from . import icons, theme
from .chat import ChatView
from .theme import col
from .widgets import HudPanel, IconButton, Waveform

SUGGESTIONS = ["What's the weather?", "Set a timer for 10 minutes", "List my windows", "Take a screenshot", "Tell me a joke"]


class InputBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(60)
        lay = QHBoxLayout(self); lay.setContentsMargins(14, 8, 10, 8); lay.setSpacing(8)
        self.edit = QLineEdit()
        self.edit.setStyleSheet("QLineEdit{background:transparent; border:none; font-size:15px; padding:4px;}")
        self.wave = Waveform(18, "ok"); self.wave.setFixedHeight(26); self.wave.hide()
        self.mic = IconButton("mic", "Speak (or press the hotkey)", 22, box=42)
        self.send = IconButton("send", "Send", 20, color=theme.C["accent"], box=42)
        lay.addWidget(self.edit, 1); lay.addWidget(self.wave); lay.addWidget(self.mic); lay.addWidget(self.send)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        focus = self.edit.hasFocus()
        p.setBrush(col("bg2", 240)); p.setPen(QPen(col("accent") if focus else col("border"), 1.5 if focus else 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 14, 14)


class ChatPage(QWidget):
    sendRequested = pyqtSignal(str)
    micClicked = pyqtSignal()

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        root = QVBoxLayout(self); root.setContentsMargins(22, 18, 22, 18); root.setSpacing(12)
        head = QHBoxLayout()
        t = QLabel("CONVERSATION"); t.setProperty("role", "caps")
        self.sub = QLabel(""); self.sub.setProperty("role", "muted")
        head.addWidget(t); head.addStretch(); head.addWidget(self.sub)
        root.addLayout(head)
        panel = HudPanel(); panel.layout().setContentsMargins(4, 4, 4, 4)
        self.view = ChatView(); panel.body.addWidget(self.view)
        root.addWidget(panel, 1)
        self.chips = QHBoxLayout(); self.chips.setSpacing(8)
        for s in SUGGESTIONS:
            b = QPushButton(s); b.setProperty("kind", "chip"); b.setCursor(Qt.PointingHandCursor); b.setMinimumWidth(b.sizeHint().width() + 24)
            b.clicked.connect(lambda _=False, x=s: self.sendRequested.emit(x))
            self.chips.addWidget(b)
        self.chips.addStretch()
        root.addLayout(self.chips)
        self.bar = InputBar()
        self.bar.edit.returnPressed.connect(self._send)
        self.bar.send.clicked.connect(self._send)
        self.bar.mic.clicked.connect(self.micClicked.emit)
        self.bar.edit.installEventFilter(self)
        root.addWidget(self.bar)
        self.view.retryRequested.connect(lambda t: t and self.sendRequested.emit(t))
        self._load_history()

    def eventFilter(self, o, e):
        if o is self.bar.edit and e.type() in (e.FocusIn, e.FocusOut):
            self.bar.update()
        return False

    def _send(self):
        t = self.bar.edit.text().strip()
        if t:
            self.bar.edit.clear()
            self.sendRequested.emit(t)

    def _load_history(self):
        hist = Chatbot.history()[-30:]
        if not hist:
            from Backend.Result import Result
            self.view.add("assistant", f"Online and ready, {Config.username()}. Talk to me by voice, or type below. "
                          "I can open and control apps and windows across your displays, set timers, check the weather, "
                          "search the web and more. I never delete anything.")
            return
        for m in hist:
            self.view.add("user" if m["role"] == "user" else "assistant", m["content"])

    # ---- engine hooks
    def on_user(self, text, source):
        self.view.add("user", text)

    def on_result(self, r):
        self.view.add("assistant", r.text, icon=r.icon, ok=r.ok, card=r.card, kind=r.kind, retryable=(not r.ok and r.kind == "error"))

    def on_state(self, s):
        self.bar.wave.setVisible(s == "listening")
        self.bar.mic.set_name("mic-off" if s == "listening" else "mic")
        if s == "thinking":
            self.view.show_typing("thinking")
        elif s in ("idle", "error"):
            self.view.hide_typing()
        self.sub.setText({"listening": "Listening…", "thinking": "Thinking…", "speaking": "Speaking…"}.get(s, ""))

    def on_level(self, v):
        self.bar.wave.level = max(self.bar.wave.level, v)

    def focus_input(self):
        self.bar.edit.setFocus()
