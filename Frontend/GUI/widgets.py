# -*- coding: utf-8 -*-
"""Soft, rounded widgets: cards, the Aura orb, ring gauges, sparklines, waveform, switch, nav and icon buttons."""
import math
import random

from PyQt5.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer, pyqtProperty, pyqtSignal
from PyQt5.QtGui import (QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient)
from PyQt5.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import icons, theme
from .theme import col


# ================================================================ cards
class Card(QFrame):
    """Rounded surface with a soft shadow and an optional title row."""

    def __init__(self, title="", icon_name=None, parent=None, chamfer=0, radius=18):
        super().__init__(parent)
        self._r = radius
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 18)
        root.setSpacing(10)
        self.header = QHBoxLayout()
        self.header.setSpacing(9)
        self._icon = QLabel()
        self._title = QLabel(title)
        self._title.setFont(theme.font(11, True))
        self._icon_name = icon_name
        if icon_name:
            self._icon.setPixmap(icons.pixmap(icon_name, theme.C["accent"], 17))
            self.header.addWidget(self._icon)
        self.header.addWidget(self._title)
        self.header.addStretch()
        if title:
            root.addLayout(self.header)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        root.addLayout(self.body, 1)

    def set_title(self, t):
        self._title.setText(t)

    def refresh(self):
        if self._icon_name:
            self._icon.setPixmap(icons.pixmap(self._icon_name, theme.C["accent"], 17))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(5, 4, -5, -6)
        sh = col("shadow")
        for i in range(7, 0, -1):               # soft shadow
            a = int((16 if theme.dark else 9) * (1 - i / 8) ** 2) + 1
            p.setPen(Qt.NoPen); p.setBrush(QColor(sh.red(), sh.green(), sh.blue(), a))
            p.drawRoundedRect(r.adjusted(-i, -i + 2, i, i + 2), self._r + i, self._r + i)
        p.setBrush(col("panel")); p.setPen(QPen(col("border"), 1))
        p.drawRoundedRect(r, self._r, self._r)


HudPanel = Card       # backwards-compatible name


class Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), col("border"))


# ================================================================ buttons
class IconButton(QToolButton):
    def __init__(self, name, tip="", size=20, color=None, active=None, parent=None, box=36, danger=False):
        super().__init__(parent)
        self._name, self._size, self._color, self._active, self._danger = name, size, color, active, danger
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(box, box)
        self.setAutoRaise(True)
        self.setStyleSheet("QToolButton{background:transparent; border:none;}")
        self._hover = False
        self.refresh()

    def set_name(self, name):
        if name != self._name:
            self._name = name
            self.refresh()

    def refresh(self):
        c = self._color or theme.C["muted"]
        a = self._active or (theme.C["err"] if self._danger else theme.C["accent"])
        self.setIcon(icons.icon(self._name, c, self._size, active=a))
        self.setIconSize(QSize(self._size, self._size))
        self.update()

    def enterEvent(self, e):
        self._hover = True; self.update(); super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False; self.update(); super().leaveEvent(e)

    def paintEvent(self, e):
        if self._hover or self.isChecked():
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            c = col("err", 40) if self._danger else (col("accent", 38) if self.isChecked() else col("hover"))
            p.setBrush(c); p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
        super().paintEvent(e)


class NavButton(QAbstractButton):
    """Sidebar item: icon with a small label, soft highlighted pill when active."""

    def __init__(self, name, label, tip, parent=None):
        super().__init__(parent)
        self._name, self._label = name, label
        self.setCheckable(True)
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(68, 62)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True; self.update()

    def leaveEvent(self, e):
        self._hover = False; self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        r = QRectF(self.rect()).adjusted(6, 3, -6, -3)
        if on:
            p.setBrush(col("accent", 36)); p.setPen(Qt.NoPen); p.drawRoundedRect(r, 14, 14)
        elif self._hover:
            p.setBrush(col("hover")); p.setPen(Qt.NoPen); p.drawRoundedRect(r, 14, 14)
        c = theme.C["accent"] if on else (theme.C["text"] if self._hover else theme.C["muted"])
        p.drawPixmap((self.width() - 22) // 2, 10, icons.pixmap(self._name, c, 22, 2.0 if not on else 2.2))
        p.setPen(QColor(c)); p.setFont(theme.font(8.5, on))
        p.drawText(QRectF(0, 36, self.width(), 18), Qt.AlignCenter, self._label)


class Switch(QAbstractButton):
    """Animated on/off switch."""

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(44, 26)
        self.setCursor(Qt.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._go)

    def _go(self, on):
        self._anim.stop(); self._anim.setStartValue(self._pos); self._anim.setEndValue(1.0 if on else 0.0); self._anim.start()

    def _get(self):
        return self._pos

    def _set(self, v):
        self._pos = v; self.update()

    pos = pyqtProperty(float, _get, _set)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = theme.mix(col("border"), col("accent"), self._pos)
        p.setBrush(track); p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0, 1, 44, 24), 12, 12)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(13 + 18 * self._pos, 13), 10, 10)


# ============================================================ the Aura orb
_STATE_LABEL = {"idle": "Ready", "listening": "Listening", "thinking": "Thinking", "speaking": "Speaking", "error": "Needs attention"}
_STATE_KEY = {"idle": "accent", "listening": "accent", "thinking": "accent2", "speaking": "accent", "error": "err"}


class Orb(QWidget):
    """A soft, breathing gradient orb (our take on a voice-assistant presence) - not a HUD."""
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state, self.level = "idle", 0.0
        self._t = 0.0
        self._spin = 0.0
        self._amp = 0.0
        self._c1, self._c2 = QColor(theme.C["accent"]), QColor(theme.C["accent2"])
        self.setMinimumSize(240, 240)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._timer = QTimer(self); self._timer.timeout.connect(self._tick); self._timer.start(33)

    def set_state(self, s):
        self.state = s

    def set_level(self, v):
        self.level = max(self.level * 0.6, v) if v > self.level else self.level * 0.85 + v * 0.15

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def _tick(self):
        if not self.isVisible():
            return
        self._t += 0.033
        self._spin += {"idle": 0.35, "listening": 0.9, "thinking": 2.6, "speaking": 1.2, "error": 0.2}[self.state] * 0.033
        tgt_amp = {"idle": 0.0, "listening": self.level, "thinking": 0.35, "speaking": 0.5 + 0.3 * math.sin(self._t * 9), "error": 0.0}[self.state]
        self._amp += (tgt_amp - self._amp) * 0.2
        k = _STATE_KEY[self.state]
        t1, t2 = QColor(theme.C[k]), QColor(theme.C["accent2"] if k != "err" else theme.C["warn"])
        self._c1, self._c2 = theme.mix(self._c1, t1, 0.1), theme.mix(self._c2, t2, 0.1)
        self.level *= 0.93
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        base = min(w, h) * 0.30
        breathe = 1 + 0.03 * math.sin(self._t * 1.6)
        R = base * breathe * (1 + 0.16 * self._amp)
        c1, c2 = self._c1, self._c2
        c3 = QColor.fromHsv((c1.hue() + 70) % 360 if c1.hue() >= 0 else 200, 150, 255)
        # ambient glow
        gr = min(R * 2.3, min(w, h) / 2 - 2)           # never wider than the widget, so no clipped edge
        g = QRadialGradient(cx, cy, gr)
        g.setColorAt(0, QColor(c1.red(), c1.green(), c1.blue(), 70 if theme.dark else 55)); g.setColorAt(0.65, QColor(c1.red(), c1.green(), c1.blue(), 18)); g.setColorAt(1, QColor(c1.red(), c1.green(), c1.blue(), 0))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QPointF(cx, cy), gr, gr)
        # ripples while listening / speaking
        if self.state in ("listening", "speaking"):
            for i in range(3):
                ph = (self._t * 0.7 + i / 3) % 1.0
                a = int(70 * (1 - ph) * (0.4 + self._amp))
                p.setPen(QPen(QColor(c1.red(), c1.green(), c1.blue(), a), 2)); p.setBrush(Qt.NoBrush)
                rr = min(R * (1.05 + 0.75 * ph), min(w, h) / 2 - 2); p.drawEllipse(QPointF(cx, cy), rr, rr)
        # body: clipped gradient blobs
        path = QPainterPath(); path.addEllipse(QPointF(cx, cy), R, R)
        p.save(); p.setClipPath(path)
        lg = QLinearGradient(cx - R, cy - R, cx + R, cy + R)
        lg.setColorAt(0, c1); lg.setColorAt(1, c2)
        p.fillPath(path, lg)
        for i, (col_, ph, rad) in enumerate(((c3, 0.0, 0.95), (c2.lighter(125), 2.1, 0.85), (QColor("#FFFFFF"), 4.2, 0.6))):
            a = self._spin * (1 + i * 0.4) + ph
            bx, by = cx + math.cos(a) * R * 0.5, cy + math.sin(a * 1.15) * R * 0.5
            rg = QRadialGradient(bx, by, R * rad)
            rg.setColorAt(0, QColor(col_.red(), col_.green(), col_.blue(), 150 if i < 2 else 70)); rg.setColorAt(1, QColor(col_.red(), col_.green(), col_.blue(), 0))
            p.fillPath(path, rg)
        hl = QRadialGradient(cx - R * 0.35, cy - R * 0.45, R * 0.9)
        hl.setColorAt(0, QColor(255, 255, 255, 120)); hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(path, hl)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.5)); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(cx, cy), R, R)
        ic = {"idle": "mic", "listening": "mic", "thinking": "cpu", "speaking": "volume-2", "error": "alert-circle"}[self.state]
        sz = int(R * 0.52)
        p.setOpacity(0.92); p.drawPixmap(int(cx - sz / 2), int(cy - sz / 2), icons.pixmap(ic, "#FFFFFF", sz, 2.0))


# ============================================================ data widgets
class Gauge(QWidget):
    """Thin ring gauge with value, label and optional sub-label."""

    def __init__(self, label, color="accent", unit="%", parent=None):
        super().__init__(parent)
        self.label, self.colorkey, self.unit = label, color, unit
        self.value, self._shown, self.sub, self.na = 0.0, 0.0, "", False
        self.setMinimumSize(104, 112)
        self._t = QTimer(self); self._t.timeout.connect(self._anim); self._t.start(40)

    def set_value(self, v, sub=""):
        self.na = v is None
        self.value = 0 if v is None else max(0, min(100, v))
        self.sub = sub

    def _anim(self):
        d = self.value - self._shown
        if abs(d) > 0.1 and self.isVisible():
            self._shown += d * 0.2
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width(), self.height() - 22) - 8
        r = QRectF((self.width() - s) / 2, 4, s, s)
        p.setPen(QPen(col("border"), 7, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush)
        p.drawArc(r, 90 * 16, -360 * 16)
        if not self.na and self._shown > 0.3:
            c = col("err") if self._shown > 90 else (col("warn") if self._shown > 75 else col(self.colorkey))
            p.setPen(QPen(c, 7, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 90 * 16, int(-360 * 16 * self._shown / 100))
        p.setPen(col("text")); p.setFont(theme.font(13, True))
        p.drawText(r.adjusted(0, -5 if self.sub else 0, 0, 0), Qt.AlignCenter, "N/A" if self.na else f"{self._shown:.0f}{self.unit}")
        if self.sub:
            p.setPen(col("muted")); p.setFont(theme.font(7.5))
            p.drawText(QRectF(r.x(), r.center().y() + 7, r.width(), 14), Qt.AlignCenter, self.sub)
        p.setPen(col("muted")); p.setFont(theme.font(9, True))
        p.drawText(QRectF(0, self.height() - 20, self.width(), 18), Qt.AlignCenter, self.label)


class Sparkline(QWidget):
    def __init__(self, color="accent", maxlen=60, parent=None):
        super().__init__(parent)
        self.colorkey, self.data, self.maxlen = color, [0.0] * maxlen, maxlen
        self.peak = 1.0
        self.setMinimumHeight(48)

    def push(self, v):
        self.data.append(float(v)); self.data = self.data[-self.maxlen:]
        self.peak = max(max(self.data), 1.0)
        if self.isVisible():
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - 4
        c = col(self.colorkey)
        pts = [QPointF(i * w / (len(self.data) - 1), h - (v / self.peak) * (h - 6) + 2) for i, v in enumerate(self.data)]
        path = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):                 # smooth curve
            mid = (a.x() + b.x()) / 2
            path.cubicTo(mid, a.y(), mid, b.y(), b.x(), b.y())
        fill = QPainterPath(path); fill.lineTo(w, h + 2); fill.lineTo(0, h + 2); fill.closeSubpath()
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor(c.red(), c.green(), c.blue(), 70)); g.setColorAt(1, QColor(c.red(), c.green(), c.blue(), 0))
        p.fillPath(fill, g)
        p.setPen(QPen(c, 2)); p.setBrush(Qt.NoBrush); p.drawPath(path)


class Waveform(QWidget):
    """Rounded equaliser bars driven by `level` (0-1) or a gentle idle animation (`mode='idle'`)."""

    def __init__(self, bars=14, color="accent", parent=None, bar_w=3, gap=3, pal=None):
        super().__init__(parent)
        self.n, self.colorkey, self.bw, self.gap, self.pal = bars, color, bar_w, gap, pal
        self.level, self.mode = 0.0, "level"
        self._v = [0.1] * bars
        self._t = 0.0
        self.setFixedWidth(bars * (bar_w + gap))
        self._timer = QTimer(self); self._timer.timeout.connect(self._tick); self._timer.start(40)

    def _tick(self):
        if not self.isVisible():
            return
        self._t += 0.04
        for i in range(self.n):
            if self.mode == "level":
                tgt = 0.12 + self.level * (0.5 + 0.5 * math.sin(self._t * 9 + i)) * 0.9 + random.random() * 0.06 * self.level
            else:
                tgt = 0.2 + 0.5 * abs(math.sin(self._t * 5 + i * 0.6)) * abs(math.sin(self._t * 1.7 + i * 0.3))
            self._v[i] += (tgt - self._v[i]) * 0.35
        self.level *= 0.9
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = col(self.colorkey, pal=self.pal)
        h = self.height()
        p.setBrush(c); p.setPen(Qt.NoPen)
        for i, v in enumerate(self._v):
            bh = max(3, min(h, v * h))
            p.drawRoundedRect(QRectF(i * (self.bw + self.gap), (h - bh) / 2, self.bw, bh), self.bw / 2, self.bw / 2)


class StatusDot(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self.key = "muted"

    def set_key(self, k):
        self.key = k; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        c = col(self.key)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 55)); p.setPen(Qt.NoPen); p.drawEllipse(0, 0, 10, 10)
        p.setBrush(c); p.drawEllipse(2, 2, 6, 6)


class Pill(QFrame):
    """Status chip: dot + text. Clickable when a tooltip/handler is attached."""
    clicked = pyqtSignal()

    def __init__(self, text="", key="muted", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self); lay.setContentsMargins(11, 5, 13, 5); lay.setSpacing(7)
        self.dot = StatusDot(); self.label = QLabel(text)
        self.label.setFont(theme.font(9.5, True))
        lay.addWidget(self.dot); lay.addWidget(self.label)
        self._key = key
        self.setCursor(Qt.PointingHandCursor)
        self.set(text, key)

    def set(self, text, key):
        self.label.setText(text); self.dot.set_key(key); self._key = key
        self.label.setStyleSheet(f"color:{theme.C['text']}; background:transparent;")
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        c = col(self._key)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 28)); p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 90), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), self.height() / 2, self.height() / 2)
