# -*- coding: utf-8 -*-
"""CHAT page: conversation, suggestion chips, text + voice input."""
from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QPainter, QPen
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from Backend import Chatbot, Config
from . import icons, theme
from .chat import ChatView
from .theme import col
from .widgets import Card, IconButton, Waveform

SUGGESTIONS = ["What's the weather?", "Set a timer for 10 minutes", "List my windows", "Take a screenshot", "Tell me about my PC"]


class InputBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(62)
        lay = QHBoxLayout(self); lay.setContentsMargins(20, 8, 10, 8); lay.setSpacing(8)
        self.edit = QLineEdit(); self.edit.setPlaceholderText(f"Message {Config.assistant_name()}…")
        self.edit.setStyleSheet("QLineEdit{background:transparent; border:none; font-size:15px; padding:4px;}")
        self.edit.setToolTip("Type a command or question\nPress Enter to send. Try: “move Chrome to display 2”.")
        self.wave = Waveform(18, "accent"); self.wave.setFixedHeight(26); self.wave.hide()
        self.mic = IconButton("mic", "Talk\nStart listening for one command.", 22, box=42); self.mic.setCheckable(False)
        self.send = QPushButton(); self.send.setCursor(Qt.PointingHandCursor); self.send.setFixedSize(42, 42)
        self.send.setToolTip("Send\nSend your message (Enter).")
        self.refresh()
        lay.addWidget(self.edit, 1); lay.addWidget(self.wave); lay.addWidget(self.mic); lay.addWidget(self.send)

    def refresh(self):
        self.send.setIcon(icons.icon("arrow-up", "#FFFFFF", 20, 2.4)); self.send.setIconSize(self.send.size() * 0.5)
        self.send.setStyleSheet(f"QPushButton{{background:{theme.C['accent']}; border:none; border-radius:21px;}} QPushButton:hover{{background:{theme.C['accent2']};}}")
        self.mic.refresh()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        focus = self.edit.hasFocus()
        sh = col("shadow")
        for i in range(5, 0, -1):
            p.setPen(Qt.NoPen); p.setBrush(type(sh)(sh.red(), sh.green(), sh.blue(), 7 if not theme.dark else 14))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2 - i, 3 - i, i - 2, i), 31 + i, 31 + i)
        p.setBrush(col("panel")); p.setPen(QPen(col("accent") if focus else col("border"), 1.6 if focus else 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -4), 29, 29)


class ChatPage(QWidget):
    sendRequested = pyqtSignal(str)
    micClicked = pyqtSignal()

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        root = QVBoxLayout(self); root.setContentsMargins(26, 22, 26, 20); root.setSpacing(12)
        head = QHBoxLayout()
        col_ = QVBoxLayout(); col_.setSpacing(2)
        t = QLabel("Chat"); t.setProperty("role", "h1")
        self.sub = QLabel("Type or talk - I understand both."); self.sub.setProperty("role", "muted")
        col_.addWidget(t); col_.addWidget(self.sub); head.addLayout(col_); head.addStretch()
        root.addLayout(head)
        panel = Card(); panel.layout().setContentsMargins(6, 6, 6, 6)
        self.view = ChatView(); panel.body.addWidget(self.view)
        root.addWidget(panel, 1)
        self.chips = QHBoxLayout(); self.chips.setSpacing(8)
        for s in SUGGESTIONS:
            b = QPushButton(s); b.setProperty("kind", "chip"); b.setCursor(Qt.PointingHandCursor); b.setMinimumWidth(b.sizeHint().width() + 24)
            b.setToolTip(f"Run this\nSends “{s}” as a message.")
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
        self._mic = "standby"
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
            self.view.add("assistant", f"Hi {Config.username()}, I'm {Config.assistant_name()}. Talk to me, or type below. "
                          "I can open and control apps and windows across your displays, set timers, take screenshots, "
                          "check the weather, search the web and more. I never delete anything.")
            return
        for m in hist:
            self.view.add("user" if m["role"] == "user" else "assistant", m["content"])

    # ---- engine hooks
    def on_user(self, text, source):
        self.view.add("user", text)

    def on_result(self, r, auto=True):
        self.view.add("assistant", r.extra.get("display_text", r.text), icon=r.icon, ok=r.ok, card=r.card, kind=r.kind, retryable=(not r.ok and r.kind == "error"),
                      provider=r.extra.get("provider"), fallback=r.extra.get("fallback", False), auto=auto)

    def on_state(self, s):
        if s == "thinking":
            self.view.show_typing("Thinking")
        elif s in ("idle", "error"):
            self.view.hide_typing()
        self.sub.setText({"listening": "Listening…", "thinking": "Thinking…", "speaking": "Speaking…"}.get(s, "Type or talk - I understand both."))

    def on_mic(self, state):
        """Single source of truth: the AudioHub's state."""
        self._mic = state
        self.bar.wave.setVisible(state == "listening")
        self.bar.mic.set_name("mic-off" if state in ("off", "error") else "mic")
        self.bar.mic.setToolTip({"off": "Microphone is off\nClick to turn it on and talk.", "error": "Microphone problem\nClick to retry.",
                                 "listening": "Listening…\nClick to stop."}.get(state, "Talk\nStart listening for one command."))

    def on_level(self, v):
        self.bar.wave.level = max(self.bar.wave.level, v)

    def focus_input(self):
        self.bar.edit.setFocus()

    def refresh_theme(self):
        self.bar.refresh()
