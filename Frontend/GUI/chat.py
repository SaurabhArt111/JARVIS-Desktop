# -*- coding: utf-8 -*-
"""Chat bubbles, typing indicator, scrollable chat view and toast notifications."""
import datetime
import html
import math
import re

from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QGuiApplication, QPainter
from PyQt5.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                             QSizePolicy, QVBoxLayout, QWidget)

from Backend import Config
from . import cards, icons, theme
from .widgets import IconButton


def rich(text: str) -> str:
    """Escape, then render ``` code blocks``` and `inline code`, newlines and bare links."""
    t = html.escape(text)
    t = re.sub(r"```(?:\w+)?\n?(.*?)```", lambda m: f'<pre style="background:{theme.C["bg"]};padding:8px;font-family:Consolas,monospace;">{m.group(1)}</pre>', t, flags=re.S)
    t = re.sub(r"`([^`]+)`", lambda m: f'<span style="font-family:Consolas,monospace;background:{theme.C["bg"]};">&nbsp;{m.group(1)}&nbsp;</span>', t)
    t = re.sub(r"(https?://[^\s<]+)", rf'<a style="color:{theme.C["accent"]}" href="\1">\1</a>', t)
    return t.replace("\n", "<br>")


class Avatar(QLabel):
    def __init__(self, name, colorkey):
        super().__init__()
        self.setFixedSize(34, 34)
        self._name, self._ck = name, colorkey

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        c = QColor(theme.C[self._ck])
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 40)); p.setPen(c)
        p.drawEllipse(QRectF(1, 1, 32, 32))
        p.drawPixmap(8, 8, icons.pixmap(self._name, theme.C[self._ck], 18))


class Bubble(QFrame):
    retry = pyqtSignal()

    def __init__(self, role, text, icon="cpu", ok=True, card=None, kind="chat", retryable=False, ts=None):
        super().__init__()
        user = role == "user"
        err = not ok and not user
        blocked = kind == "blocked"
        ck = "err" if err else ("warn" if blocked else ("accent" if not user else "accent2"))
        self._user, self._ck = user, ck
        outer = QHBoxLayout(self); outer.setContentsMargins(6, 4, 6, 4); outer.setSpacing(10)
        av = Avatar("user" if user else icon if (err or blocked) else "cpu", ck)
        body = QVBoxLayout(); body.setSpacing(5)
        name = Config.username() if user else Config.assistant_name()
        head = QLabel(f"{name.upper()}  <span style='color:{theme.C['muted']}'>·  {(ts or datetime.datetime.now()).strftime('%I:%M %p').lstrip('0')}</span>")
        head.setFont(theme.font(8.5, True, spacing=1.2)); head.setStyleSheet(f"color:{theme.C[ck]}; background:transparent;")
        self.msg = QLabel(rich(text))
        self.msg.setTextFormat(Qt.RichText); self.msg.setWordWrap(True)
        self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.msg.setOpenExternalLinks(True)
        self.msg.setFont(theme.font())
        self.msg.setStyleSheet("background: transparent;")
        body.addWidget(head); body.addWidget(self.msg)
        cw = cards.build(card) if card else None
        if cw:
            holder = QFrame(); holder.setObjectName("cardholder"); holder.setStyleSheet(f"QFrame#cardholder{{background:{theme.C['bg']}; border:1px solid {theme.C['border']}; border-radius:10px;}}")
            hl = QVBoxLayout(holder); hl.setContentsMargins(12, 10, 12, 10); hl.addWidget(cw)
            body.addWidget(holder)
        if retryable:
            b = QPushButton("  Retry"); b.setProperty("kind", "ghost"); b.setCursor(Qt.PointingHandCursor)
            b.setIcon(icons.icon("refresh-cw", theme.C["accent"], 14)); b.clicked.connect(self.retry.emit)
            b.setFixedWidth(100); body.addWidget(b)
        wrap = QWidget(); wl = QVBoxLayout(wrap); wl.setContentsMargins(0, 0, 0, 0); wl.addLayout(body)
        self.copy_btn = IconButton("copy", "Copy", 14, box=26)
        self.copy_btn.clicked.connect(lambda: QGuiApplication.clipboard().setText(text))
        self.copy_btn.hide()
        if user:
            outer.addStretch(1); outer.addWidget(self.copy_btn, 0, Qt.AlignTop); outer.addWidget(wrap, 0); outer.addWidget(av, 0, Qt.AlignTop)
            wrap.setMaximumWidth(620)
        else:
            outer.addWidget(av, 0, Qt.AlignTop); outer.addWidget(wrap, 0); outer.addWidget(self.copy_btn, 0, Qt.AlignTop); outer.addStretch(1)
            wrap.setMaximumWidth(760)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self._wrap = wrap
        wrap.setMinimumWidth(min(380, 40 + 9 * max(len(text), 20)))
        fx = QGraphicsOpacityEffect(self); fx.setOpacity(0); self.setGraphicsEffect(fx)
        a = QPropertyAnimation(fx, b"opacity", self); a.setDuration(260); a.setStartValue(0); a.setEndValue(1)
        a.setEasingCurve(QEasingCurve.OutCubic); a.finished.connect(lambda: self.setGraphicsEffect(None)); a.start()
        self._anim = a

    def enterEvent(self, e):
        self.copy_btn.show(); super().enterEvent(e)

    def leaveEvent(self, e):
        self.copy_btn.hide(); super().leaveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        wrap_g = self._wrap.geometry().adjusted(-12, -8, 12, 8)
        c = QColor(theme.C[self._ck])
        fill = QColor(theme.C["user"]) if self._user else QColor(theme.C["panel"])
        fill.setAlpha(230)
        p.setBrush(fill)
        p.setPen(QColor(c.red(), c.green(), c.blue(), 90 if not self._user else 60))
        p.drawRoundedRect(QRectF(wrap_g), 12, 12)


class Typing(QFrame):
    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self); lay.setContentsMargins(6, 4, 6, 4); lay.setSpacing(10)
        lay.addWidget(Avatar("cpu", "accent"), 0, Qt.AlignTop)
        self.lbl = QLabel("thinking"); self.lbl.setFont(theme.font(10, True, spacing=1)); self.lbl.setStyleSheet(f"color:{theme.C['muted']}; background:transparent;")
        lay.addWidget(self.lbl); lay.addStretch()
        self._n = 0
        self._t = QTimer(self); self._t.timeout.connect(self._tick); self._t.start(380)

    def set_text(self, text):
        self._base = text; 

    def _tick(self):
        self._n = (self._n + 1) % 4
        self.lbl.setText(getattr(self, "_base", "thinking") + "." * self._n)


class ChatView(QScrollArea):
    retryRequested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.host = QWidget(); self.host.setStyleSheet("background: transparent;")
        self.lay = QVBoxLayout(self.host); self.lay.setContentsMargins(14, 14, 14, 14); self.lay.setSpacing(6)
        self.lay.addStretch(1)
        self.setWidget(self.host)
        self._typing = None
        self.last_user = ""
        self.empty = QLabel("Say “Jarvis …” or type a command below.")
        self.empty.setAlignment(Qt.AlignCenter); self.empty.setProperty("role", "muted")
        self.lay.insertWidget(0, self.empty)
        self.verticalScrollBar().rangeChanged.connect(lambda *_: self._stick())
        self._stick_pending = False

    def _stick(self):
        if self._stick_pending:
            sb = self.verticalScrollBar(); sb.setValue(sb.maximum())

    def add(self, role, text, **kw):
        self.hide_typing()
        if self.empty:
            self.empty.hide(); self.empty.deleteLater(); self.empty = None
        if role == "user":
            self.last_user = text
        b = Bubble(role, text, **kw)
        b.retry.connect(lambda: self.retryRequested.emit(self.last_user))
        self.lay.insertWidget(self.lay.count() - 1, b)
        self._stick_pending = True
        QTimer.singleShot(30, self._stick)
        QTimer.singleShot(400, lambda: setattr(self, "_stick_pending", False))
        return b

    def show_typing(self, text="thinking"):
        if self._typing is None:
            self._typing = Typing(); self.lay.insertWidget(self.lay.count() - 1, self._typing)
        self._typing.set_text(text)
        self._stick_pending = True
        QTimer.singleShot(30, self._stick)

    def hide_typing(self):
        if self._typing is not None:
            self._typing.hide(); self._typing.deleteLater(); self._typing = None


# ================================================================ toasts
class Toast(QFrame):
    def __init__(self, level, title, msg, parent):
        super().__init__(parent)
        key = {"info": "accent", "success": "ok", "warn": "warn", "error": "err"}.get(level, "accent")
        ic = {"info": "info", "success": "check-circle", "warn": "alert-triangle", "error": "x-octagon"}.get(level, "info")
        c = theme.C[key]
        self.setStyleSheet(f"QFrame#toast{{background:{theme.C['panel2']}; border:1px solid {c}; border-left:4px solid {c}; border-radius:10px;}}")
        self.setObjectName("toast"); self.setFixedWidth(340)
        lay = QHBoxLayout(self); lay.setContentsMargins(14, 12, 14, 12); lay.setSpacing(12)
        i = QLabel(); i.setPixmap(icons.pixmap(ic, c, 22)); i.setStyleSheet("background:transparent; border:none;")
        col = QVBoxLayout(); col.setSpacing(2)
        t = QLabel(title); t.setFont(theme.font(10.5, True)); t.setStyleSheet("background:transparent; border:none;")
        m = QLabel(msg); m.setWordWrap(True); m.setFont(theme.font(9.5)); m.setStyleSheet(f"color:{theme.C['muted']}; background:transparent; border:none;")
        col.addWidget(t); col.addWidget(m)
        lay.addWidget(i, 0, Qt.AlignTop); lay.addLayout(col, 1)
        self.adjustSize()


class ToastHost(QWidget):
    """Stacks toasts at the bottom-right of its parent window."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._items = []
        parent.installEventFilter(self)

    def eventFilter(self, o, e):
        if o is self.parent() and e.type() == e.Resize:
            self._layout()
        return False

    def show_toast(self, level, title, msg, ms=5000):
        # de-duplicate identical messages
        for t, _ in self._items:
            if getattr(t, "_key", None) == (title, msg):
                return
        t = Toast(level, title, msg, self.parent())
        t._key = (title, msg)
        t.show(); t.raise_()
        fx = QGraphicsOpacityEffect(t); t.setGraphicsEffect(fx)
        a = QPropertyAnimation(fx, b"opacity", t); a.setDuration(220); a.setStartValue(0); a.setEndValue(1); a.start()
        self._items.append((t, a))
        self._layout()
        QTimer.singleShot(ms, lambda: self._dismiss(t))

    def _dismiss(self, t):
        fx = t.graphicsEffect()
        a = QPropertyAnimation(fx, b"opacity", t); a.setDuration(260); a.setStartValue(1); a.setEndValue(0)
        a.finished.connect(lambda: self._remove(t)); a.start(); t._out = a

    def _remove(self, t):
        self._items = [(x, a) for x, a in self._items if x is not t]
        t.hide(); t.deleteLater(); self._layout()

    def _layout(self):
        p = self.parent()
        y = p.height() - 24
        for t, _ in reversed(self._items):
            t.adjustSize()
            y -= t.height()
            t.move(p.width() - t.width() - 24, y)
            y -= 10
