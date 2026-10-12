# -*- coding: utf-8 -*-
"""Rich result cards (weather, timer, windows, displays, stats ...) shared by the chat and the Dynamic Island."""
import math
import time

from PyQt5.QtCore import QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import icons, theme
from .theme import col


def _label(text, pt=None, bold=False, color="text", wrap=False, spacing=0):
    l = QLabel(text)
    l.setFont(theme.font(pt, bold, spacing=spacing))
    l.setStyleSheet(f"color: {theme.C[color]}; background: transparent;")
    l.setWordWrap(wrap)
    return l


def _icon_label(name, color, size=22):
    l = QLabel()
    l.setPixmap(icons.pixmap(name, theme.C[color] if color in theme.C else color, size))
    l.setFixedSize(size + 4, size + 4)
    l.setStyleSheet("background: transparent;")
    return l


class _Bar(QWidget):
    def __init__(self, value, colorkey="accent", h=8):
        super().__init__()
        self.value, self.colorkey = max(0, min(100, value)), colorkey
        self.setFixedHeight(h)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        p.setBrush(QColor(255, 255, 255, 30)); p.setPen(Qt.NoPen); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        c = col(self.colorkey)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(0, 0, max(r.height(), r.width() * self.value / 100), r.height()), r.height() / 2, r.height() / 2)


class _Ring(QWidget):
    """Countdown ring for timers."""

    def __init__(self, seconds, ends):
        super().__init__()
        self.total, self.ends = max(1, seconds), ends
        self.setFixedSize(64, 64)
        self.label = QLabel(self); self.label.setAlignment(Qt.AlignCenter)
        self.label.setGeometry(0, 0, 64, 64)
        self.label.setFont(theme.font(10, True, mono=True)); self.label.setStyleSheet("background: transparent; color: white;")
        self._t = QTimer(self); self._t.timeout.connect(self._tick); self._t.start(200)
        self._tick()

    def left(self):
        return max(0, self.ends - time.time())

    def _tick(self):
        s = int(math.ceil(self.left()))
        self.label.setText(f"{s // 60:02d}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{(s % 3600) // 60:02d}")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(5, 5, 54, 54)
        p.setPen(QPen(QColor(255, 255, 255, 36), 5)); p.drawEllipse(r)
        frac = self.left() / self.total
        p.setPen(QPen(col("warn"), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 90 * 16, int(-360 * 16 * frac))


class _DisplayMap(QWidget):
    def __init__(self, items):
        super().__init__()
        self.items = items
        self.setFixedHeight(64)
        self.setMinimumWidth(40 * max(1, len(items)) + 20)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        total_w = sum(i["w"] for i in self.items) or 1
        scale = (self.width() - 8 * len(self.items)) / total_w
        x = 0
        for it in self.items:
            w, h = max(30, it["w"] * scale), max(22, min(56, it["h"] * scale))
            r = QRectF(x, (self.height() - h) / 2, w, h)
            p.setPen(QPen(col("accent"), 1.6)); p.setBrush(col("accent", 30)); p.drawRoundedRect(r, 5, 5)
            p.setPen(col("text")); p.setFont(theme.font(9, True))
            p.drawText(r, Qt.AlignCenter, f"{it['index']}{' ★' if it.get('primary') else ''}")
            x += w + 8


def build(card: dict, parent=None) -> QWidget:
    """Return a widget for the card dict, or None."""
    if not card:
        return None
    t = card.get("type")
    w = QWidget(parent)
    w.setStyleSheet("background: transparent;")
    lay = QHBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(12)

    if t == "level":
        lay.addWidget(_icon_label(card.get("icon", "volume-2"), "accent", 26))
        col_ = QVBoxLayout(); col_.setSpacing(5)
        top = QHBoxLayout(); top.addWidget(_label(card.get("label", ""), 10, True)); top.addStretch()
        top.addWidget(_label(f"{int(card.get('value', 0))}%", 10, True, "accent"))
        col_.addLayout(top); col_.addWidget(_Bar(card.get("value", 0)))
        lay.addLayout(col_, 1)
    elif t == "timer":
        lay.addWidget(_Ring(card["seconds"], card["ends"]))
        col_ = QVBoxLayout(); col_.setSpacing(2)
        col_.addWidget(_label(card.get("label", "Timer"), 12, True)); col_.addWidget(_label("Counting down", 9, False, "muted"))
        lay.addLayout(col_, 1)
    elif t == "weather":
        big = _label(f"{card['temp']}°", 30, True, "text")
        lay.addWidget(_icon_label("cloud", "accent", 34)); lay.addWidget(big)
        col_ = QVBoxLayout(); col_.setSpacing(1)
        col_.addWidget(_label(card["city"], 11, True)); col_.addWidget(_label(card["desc"], 10, False, "muted"))
        col_.addWidget(_label(f"Feels {card['feels']}°  ·  {card['humidity']}% humidity  ·  {card['wind']} km/h", 9, False, "muted"))
        lay.addLayout(col_, 1)
    elif t == "window":
        lay.addWidget(_icon_label("layout", "accent", 26))
        col_ = QVBoxLayout(); col_.setSpacing(1)
        col_.addWidget(_label(card.get("verb", ""), 9, True, "muted", spacing=1.2))
        title = card.get("title", "")
        col_.addWidget(_label(title if len(title) < 46 else title[:44] + "…", 11, True))
        lay.addLayout(col_, 1)
        lay.addWidget(_label(f"DISPLAY {card.get('display', 1)}", 9, True, "accent", spacing=1.2))
    elif t == "windows":
        v = QVBoxLayout(w); v.setSpacing(4); lay.setParent(None)
        for it in card["items"][:6]:
            row = QHBoxLayout(); row.setSpacing(8)
            row.addWidget(_icon_label("minimize-2" if it.get("min") else "square", "muted", 12))
            row.addWidget(_label(f"{it['process'].title()}  ·  {it['title'][:34]}", 9.5), 1)
            row.addWidget(_label(f"D{it['display']}", 9, True, "accent"))
            v.addLayout(row)
        return w
    elif t == "displays":
        lay.addWidget(_DisplayMap(card["items"]))
        lay.addStretch()
    elif t == "stats":
        v = QVBoxLayout(w); v.setSpacing(5); lay.setParent(None)
        for k, label in (("cpu", "CPU"), ("ram", "RAM"), ("disk", "DISK")):
            row = QHBoxLayout(); row.setSpacing(10)
            row.addWidget(_label(label, 9, True, "muted", spacing=1.2), 0)
            bar = _Bar(card.get(k, 0), "warn" if card.get(k, 0) > 80 else "accent"); row.addWidget(bar, 1)
            row.addWidget(_label(f"{card.get(k, 0):.0f}%", 9.5, True))
            v.addLayout(row)
        b = card.get("battery")
        if b:
            row = QHBoxLayout(); row.addWidget(_icon_label("battery-charging" if b["plugged"] else "battery", "ok", 14))
            row.addWidget(_label(f"Battery {b['percent']}%" + ("  ·  charging" if b["plugged"] else ""), 9.5)); row.addStretch(); v.addLayout(row)
        return w
    elif t == "notify":
        lay.addWidget(_icon_label(card.get("icon", "bell"), "warn", 28))
        col_ = QVBoxLayout(); col_.setSpacing(1)
        col_.addWidget(_label(card.get("title", ""), 12, True)); col_.addWidget(_label(card.get("subtitle", ""), 10, False, "muted", wrap=True))
        lay.addLayout(col_, 1)
    else:  # info
        lay.addWidget(_icon_label(card.get("icon", "check-circle"), "accent", 26))
        col_ = QVBoxLayout(); col_.setSpacing(1)
        col_.addWidget(_label(card.get("title", ""), 12, True, wrap=True))
        if card.get("subtitle"):
            col_.addWidget(_label(card["subtitle"], 9.5, False, "muted", wrap=True))
        lay.addLayout(col_, 1)
    return w
