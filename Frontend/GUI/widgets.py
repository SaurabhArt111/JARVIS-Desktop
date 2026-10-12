# -*- coding: utf-8 -*-
"""Custom-painted HUD widgets: panels, the reactor orb, gauges, sparklines, waveform, nav buttons."""
import math
import random
import time

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                         QPolygonF, QRadialGradient)
from PyQt5.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import icons, theme
from .theme import col


# =============================================================== panels
class HudPanel(QFrame):
    """Game-style panel: chamfered corners, accent corner brackets, titled header."""

    def __init__(self, title="", icon_name=None, parent=None, chamfer=14):
        super().__init__(parent)
        self._cut = chamfer
        self.setAttribute(Qt.WA_StyledBackground, False)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 14)
        root.setSpacing(10)
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        self._icon = QLabel()
        self._title = QLabel(title.upper())
        self._title.setProperty("role", "caps")
        if icon_name:
            self._icon.setPixmap(icons.pixmap(icon_name, theme.C["accent"], 16))
            self.header.addWidget(self._icon)
        self.header.addWidget(self._title)
        self.header.addStretch()
        if title:
            root.addLayout(self.header)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        root.addLayout(self.body, 1)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, c = self.width() - 1, self.height() - 1, self._cut
        path = QPainterPath()
        path.moveTo(c, 0); path.lineTo(w, 0); path.lineTo(w, h - c); path.lineTo(w - c, h)
        path.lineTo(0, h); path.lineTo(0, c); path.closeSubpath()
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, col("panel2", 235)); g.setColorAt(1, col("panel", 235))
        p.fillPath(path, QBrush(g))
        p.setPen(QPen(col("border"), 1))
        p.drawPath(path)
        a = col("accent"); p.setPen(QPen(a, 2))
        L = 18
        p.drawLine(c, 0, c + L, 0); p.drawLine(0, c, 0, c + L)                      # top-left bracket
        p.drawLine(w - L, h, w - c, h); p.drawLine(w, h - c - L, w, h - c)          # bottom-right bracket
        p.drawLine(0, c, c, 0)
        p.drawLine(w - c, h, w, h - c)


class Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)

    def paintEvent(self, _):
        p = QPainter(self)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, col("accent", 160)); g.setColorAt(1, col("accent", 0))
        p.fillRect(self.rect(), g)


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
            c = col("err" if self._danger else "accent", 38)
            p.setBrush(c); p.setPen(Qt.NoPen)
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        super().paintEvent(e)


class NavButton(QAbstractButton):
    """Left-rail navigation button with glowing active bar."""

    def __init__(self, name, tip, parent=None):
        super().__init__(parent)
        self._name = name
        self.setCheckable(True)
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(64, 56)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True; self.update()

    def leaveEvent(self, e):
        self._hover = False; self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        if on or self._hover:
            g = QLinearGradient(0, 0, self.width(), 0)
            g.setColorAt(0, col("accent", 70 if on else 28)); g.setColorAt(1, col("accent", 0))
            p.fillRect(self.rect(), g)
        if on:
            p.fillRect(0, 10, 3, self.height() - 20, col("accent"))
        c = theme.C["accent"] if on else (theme.C["text"] if self._hover else theme.C["muted"])
        pm = icons.pixmap(self._name, c, 24)
        p.drawPixmap((self.width() - 24) // 2, (self.height() - 24) // 2, pm)


# ============================================================ reactor orb
_STATE_COLOR = {"idle": "accent", "listening": "ok", "thinking": "warn", "speaking": "accent2", "error": "err"}
_STATE_LABEL = {"idle": "STANDBY", "listening": "LISTENING", "thinking": "PROCESSING", "speaking": "SPEAKING", "error": "FAULT"}


class Orb(QWidget):
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state, self.level = "idle", 0.0
        self._cur = QColor(theme.C["accent"])
        self._t = 0.0
        self._a1 = self._a2 = 0.0
        self._bars = [0.0] * 72
        self.setMinimumSize(260, 260)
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
        self._t += 0.033
        speed = {"idle": 0.4, "listening": 1.0, "thinking": 3.2, "speaking": 1.4, "error": 0.2}[self.state]
        self._a1 = (self._a1 + speed * 1.6) % 360
        self._a2 = (self._a2 - speed * 2.4) % 360
        tgt = QColor(theme.C[_STATE_COLOR[self.state]])
        self._cur = theme.mix(self._cur, tgt, 0.12)
        self.level *= 0.94
        for i in range(len(self._bars)):
            if self.state == "listening":
                target = self.level * (0.5 + 0.5 * math.sin(self._t * 6 + i * 0.7)) + random.random() * self.level * 0.4
            elif self.state == "speaking":
                target = 0.25 + 0.25 * math.sin(self._t * 7 + i * 0.5) * math.sin(self._t * 3 + i * 0.2)
            elif self.state == "thinking":
                target = 0.12 + 0.1 * math.sin(self._t * 5 - i * 0.35)
            else:
                target = 0.03 + 0.02 * math.sin(self._t * 1.3 + i * 0.3)
            self._bars[i] += (max(0.0, target) - self._bars[i]) * 0.35
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        s = min(w, h)
        cx, cy = w / 2, h / 2
        R = s * 0.46
        c = QColor(self._cur)
        breathe = 1 + 0.025 * math.sin(self._t * 2)
        # soft glow
        g = QRadialGradient(cx, cy, R * 1.25)
        g.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), 90)); g.setColorAt(0.55, QColor(c.red(), c.green(), c.blue(), 26))
        g.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QPointF(cx, cy), R * 1.25, R * 1.25)

        # tick ring
        p.save(); p.translate(cx, cy); p.rotate(self._a1 * 0.25)
        for i in range(90):
            ang = i * 4
            long = i % 6 == 0
            pen = QPen(QColor(c.red(), c.green(), c.blue(), 190 if long else 85), 1.6 if long else 1)
            p.setPen(pen)
            p.save(); p.rotate(ang)
            p.drawLine(QPointF(0, -R), QPointF(0, -R + (11 if long else 5)))
            p.restore()
        p.restore()

        # dashed ring (rotating)
        p.save(); p.translate(cx, cy); p.rotate(self._a1)
        pen = QPen(QColor(c.red(), c.green(), c.blue(), 150), 2); pen.setDashPattern([6, 8]); p.setPen(pen); p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(0, 0), R * 0.86, R * 0.86); p.restore()

        # three arc segments (counter-rotating)
        p.save(); p.translate(cx, cy); p.rotate(self._a2)
        pen = QPen(c, 4, Qt.SolidLine, Qt.RoundCap); p.setPen(pen)
        r = R * 0.74
        for k in range(3):
            p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), int((k * 120 + 8) * 16), int(78 * 16))
        p.restore()

        # radial bars (audio)
        p.save(); p.translate(cx, cy)
        n = len(self._bars)
        r0 = R * 0.52
        for i, b in enumerate(self._bars):
            p.save(); p.rotate(i * 360 / n)
            p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 230), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, -r0), QPointF(0, -r0 - 3 - b * R * 0.38))
            p.restore()
        p.restore()

        # core
        core = R * 0.42 * breathe * (1 + (self.level * 0.18 if self.state == "listening" else 0))
        g = QRadialGradient(cx, cy - core * 0.2, core)
        g.setColorAt(0, QColor(255, 255, 255, 235)); g.setColorAt(0.35, QColor(c.red(), c.green(), c.blue(), 240))
        g.setColorAt(1, QColor(c.red() // 4, c.green() // 4, c.blue() // 4 + 20, 255))
        p.setBrush(g); p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 220), 2))
        p.drawEllipse(QPointF(cx, cy), core, core)
        ic = {"idle": "mic", "listening": "mic", "thinking": "cpu", "speaking": "volume-2", "error": "alert-triangle"}[self.state]
        sz = int(core * 0.9)
        p.drawPixmap(int(cx - sz / 2), int(cy - sz / 2), icons.pixmap(ic, "#031018", sz, 2.2))


# ============================================================ data widgets
class Gauge(QWidget):
    """Arc gauge (270 degrees) with label and value."""

    def __init__(self, label, color="accent", unit="%", parent=None):
        super().__init__(parent)
        self.label, self.colorkey, self.unit = label, color, unit
        self.value, self._shown = 0.0, 0.0
        self.sub = ""
        self.na = False
        self.setMinimumSize(110, 110)
        self._t = QTimer(self); self._t.timeout.connect(self._anim); self._t.start(40)

    def set_value(self, v, sub=""):
        self.na = v is None
        self.value = 0 if v is None else max(0, min(100, v))
        self.sub = sub

    def _anim(self):
        d = self.value - self._shown
        if abs(d) > 0.1:
            self._shown += d * 0.2
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width(), self.height()) - 12
        r = QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s)
        base = col(self.colorkey)
        hot = self._shown > 85
        arc = col("err") if hot else base
        p.setPen(QPen(col("border"), 7, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r.adjusted(5, 5, -5, -5), 225 * 16, -270 * 16)
        if not self.na:
            pen = QPen(arc, 7, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(r.adjusted(5, 5, -5, -5), 225 * 16, int(-270 * 16 * self._shown / 100))
        p.setPen(col("text"))
        p.setFont(theme.font(15 if self.height() > 90 else 11, True))
        p.drawText(r.adjusted(0, -14, 0, 0), Qt.AlignCenter, "N/A" if self.na else f"{self._shown:.0f}{self.unit}")
        if self.sub:
            p.setPen(col("muted")); p.setFont(theme.font(8))
            p.drawText(QRectF(r.x(), r.center().y() + 2, r.width(), 14), Qt.AlignCenter, self.sub)
        p.setPen(col("muted")); p.setFont(theme.font(8.5, True, spacing=1.5))
        p.drawText(QRectF(r.x(), r.bottom() - 14, r.width(), 14), Qt.AlignCenter, self.label)


class Sparkline(QWidget):
    def __init__(self, color="accent", maxlen=60, parent=None):
        super().__init__(parent)
        self.colorkey, self.data, self.maxlen = color, [0.0] * maxlen, maxlen
        self.peak = 1.0
        self.setMinimumHeight(54)

    def push(self, v):
        self.data.append(float(v)); self.data = self.data[-self.maxlen:]
        self.peak = max(max(self.data), 1.0)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - 4
        c = col(self.colorkey)
        p.setPen(QPen(col("border", 120), 1, Qt.DotLine))
        for i in (1, 2, 3):
            p.drawLine(0, int(h * i / 4), w, int(h * i / 4))
        pts = [QPointF(i * w / (len(self.data) - 1), h - (v / self.peak) * (h - 6) + 2) for i, v in enumerate(self.data)]
        path = QPainterPath(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        fill = QPainterPath(path); fill.lineTo(w, h + 2); fill.lineTo(0, h + 2); fill.closeSubpath()
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor(c.red(), c.green(), c.blue(), 90)); g.setColorAt(1, QColor(c.red(), c.green(), c.blue(), 0))
        p.fillPath(fill, g)
        p.setPen(QPen(c, 2)); p.setBrush(Qt.NoBrush); p.drawPath(path)


class Waveform(QWidget):
    """Equaliser bars. `active` animates; `level` (0-1) drives amplitude when listening."""

    def __init__(self, bars=14, color="accent", parent=None, bar_w=3, gap=3):
        super().__init__(parent)
        self.n, self.colorkey, self.bw, self.gap = bars, color, bar_w, gap
        self.level, self.active, self.mode = 0.0, False, "level"   # level | idle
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
        c = col(self.colorkey)
        h = self.height()
        for i, v in enumerate(self._v):
            bh = max(3, min(h, v * h))
            x = i * (self.bw + self.gap)
            p.setBrush(c); p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(x, (h - bh) / 2, self.bw, bh), self.bw / 2, self.bw / 2)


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
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 60)); p.setPen(Qt.NoPen); p.drawEllipse(0, 0, 10, 10)
        p.setBrush(c); p.drawEllipse(2, 2, 6, 6)


class Pill(QFrame):
    """Small status pill: dot + text."""

    def __init__(self, text="", key="muted", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self); lay.setContentsMargins(10, 4, 12, 4); lay.setSpacing(7)
        self.dot = StatusDot(); self.label = QLabel(text)
        self.label.setFont(theme.font(9, True, spacing=1))
        lay.addWidget(self.dot); lay.addWidget(self.label)
        self.set(text, key)

    def set(self, text, key):
        self.label.setText(text.upper()); self.dot.set_key(key); self._key = key; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        c = col(self._key)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 22)); p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 110), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), self.height() / 2, self.height() / 2)
