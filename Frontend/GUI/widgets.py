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


class AuraOrb(QWidget):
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


Orb = AuraOrb     # backwards-compatible name


# ================================================== Reactor orb (the arc-reactor rings)
class ReactorOrb(QWidget):
    """Concentric rotating rings, tick marks and audio bars around a glowing core."""
    clicked = pyqtSignal()
    KEYS = {"idle": "accent", "listening": "ok", "thinking": "warn", "speaking": "accent2", "error": "err"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state, self.level = "idle", 0.0
        self._cur = QColor(theme.C["accent"])
        self._t = self._a1 = self._a2 = 0.0
        self._bars = [0.0] * 72
        self.setMinimumSize(220, 220)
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
        speed = {"idle": 0.4, "listening": 1.0, "thinking": 3.2, "speaking": 1.4, "error": 0.2}[self.state]
        self._a1 = (self._a1 + speed * 1.6) % 360
        self._a2 = (self._a2 - speed * 2.4) % 360
        self._cur = theme.mix(self._cur, QColor(theme.C[self.KEYS[self.state]]), 0.12)
        self.level *= 0.94
        for i in range(len(self._bars)):
            if self.state == "listening":
                tgt = self.level * (0.5 + 0.5 * math.sin(self._t * 6 + i * 0.7)) + random.random() * self.level * 0.4
            elif self.state == "speaking":
                tgt = 0.25 + 0.25 * math.sin(self._t * 7 + i * 0.5) * math.sin(self._t * 3 + i * 0.2)
            elif self.state == "thinking":
                tgt = 0.12 + 0.1 * math.sin(self._t * 5 - i * 0.35)
            else:
                tgt = 0.03 + 0.02 * math.sin(self._t * 1.3 + i * 0.3)
            self._bars[i] += (max(0.0, tgt) - self._bars[i]) * 0.35
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        R = min(w, h) * 0.46
        c = QColor(self._cur)
        k = 1.0 if theme.dark else 0.7                       # softer on light backgrounds
        breathe = 1 + 0.025 * math.sin(self._t * 2)
        g = QRadialGradient(cx, cy, R * 1.2)
        g.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), int(90 * k))); g.setColorAt(0.55, QColor(c.red(), c.green(), c.blue(), int(26 * k)))
        g.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QPointF(cx, cy), R * 1.2, R * 1.2)
        p.save(); p.translate(cx, cy); p.rotate(self._a1 * 0.25)               # tick ring
        for i in range(90):
            long = i % 6 == 0
            p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 200 if long else 90), 1.6 if long else 1))
            p.save(); p.rotate(i * 4)
            p.drawLine(QPointF(0, -R), QPointF(0, -R + (11 if long else 5)))
            p.restore()
        p.restore()
        p.save(); p.translate(cx, cy); p.rotate(self._a1)                       # dashed ring
        pen = QPen(QColor(c.red(), c.green(), c.blue(), 150), 2); pen.setDashPattern([6, 8]); p.setPen(pen); p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(0, 0), R * 0.86, R * 0.86); p.restore()
        p.save(); p.translate(cx, cy); p.rotate(self._a2)                       # counter-rotating arcs
        p.setPen(QPen(c, 4, Qt.SolidLine, Qt.RoundCap))
        r = R * 0.74
        for i in range(3):
            p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), int((i * 120 + 8) * 16), int(78 * 16))
        p.restore()
        p.save(); p.translate(cx, cy)                                           # audio bars
        r0 = R * 0.52
        for i, b in enumerate(self._bars):
            p.save(); p.rotate(i * 360 / len(self._bars))
            p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 230), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, -r0), QPointF(0, -r0 - 3 - b * R * 0.38))
            p.restore()
        p.restore()
        core = R * 0.42 * breathe * (1 + (self.level * 0.18 if self.state == "listening" else 0))
        cg = QRadialGradient(cx, cy - core * 0.2, core)
        cg.setColorAt(0, QColor(255, 255, 255, 235)); cg.setColorAt(0.35, QColor(c.red(), c.green(), c.blue(), 240))
        cg.setColorAt(1, QColor(c.red() // 4, c.green() // 4, c.blue() // 4 + 20, 255))
        p.setBrush(cg); p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 220), 2))
        p.drawEllipse(QPointF(cx, cy), core, core)
        ic = {"idle": "mic", "listening": "mic", "thinking": "cpu", "speaking": "volume-2", "error": "alert-triangle"}[self.state]
        sz = int(core * 0.9)
        p.drawPixmap(int(cx - sz / 2), int(cy - sz / 2), icons.pixmap(ic, "#06121C", sz, 2.2))


# ============================================ Particle orb (3D dot sphere)
class ParticleOrb(QWidget):
    """700 dots on a rotating sphere, sweeping glow bands, an equatorial ring and orbiting particles - on a dark stage."""
    clicked = pyqtSignal()
    TASKS = ["Analyzing context...", "Searching vector space...", "Optimizing response...", "Synthesizing knowledge...",
             "Validating logic gates...", "Refining linguistic tone...", "Mapping semantic clusters...", "Resolving tensor fields..."]
    N = 700

    def __init__(self, parent=None):
        super().__init__(parent)
        import numpy as np
        self.np = np
        self.state, self.level = "idle", 0.0
        i = np.arange(self.N)
        phi = np.arccos(-1 + 2 * i / self.N)
        theta = np.sqrt(self.N * np.pi) * phi
        self.pts = np.stack([np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)], axis=1)   # unit sphere
        rng = np.random.default_rng(7)
        self.size = rng.random(self.N) * 1.5 + 0.8
        self.warm = rng.random(self.N) > 0.92
        self.bands = [[-1.0, 0.9, 60 / 180, 0.0], [-0.1, 1.3, 40 / 180, 0.7 * math.pi], [0.7, 0.6, 80 / 180, 1.4 * math.pi]]  # y, speed, width, phase (staggered so it always looks alive)
        self.parts = [dict(a=rng.random() * 6.283, r=1.1 + rng.random() * 0.3, sp=(rng.random() * 0.003 + 0.001) * (1 if rng.random() > .5 else -1),
                           sz=rng.random() * 1.5 + 0.5, op=rng.random() * 0.4 + 0.1, yo=(rng.random() - .5) * 1.5) for _ in range(18)]
        self.rx = self.ry = 0.0
        self.t = 0.0
        self._task, self._task_t, self._amp = 0, 0.0, 0.0
        self.setMinimumSize(220, 220)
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
        dt = 0.033
        self.t += dt
        k = {"idle": 1.0, "listening": 1.7, "thinking": 3.0, "speaking": 2.0, "error": 0.5}[self.state]
        self.rx += 0.008 * k
        self.ry += 0.014 * k
        for b in self.bands:
            b[0] += b[1] * dt * 60 / 180
            if b[0] > 1.3:
                b[0] = -1.3
        for pt in self.parts:
            pt["a"] += pt["sp"] * 2
        tgt = {"idle": 0.0, "listening": self.level, "thinking": 0.15, "speaking": 0.3 + 0.2 * math.sin(self.t * 9), "error": 0.0}[self.state]
        self._amp += (tgt - self._amp) * 0.2
        self.level *= 0.93
        self._task_t += dt
        if self._task_t > 2.2:
            self._task_t, self._task = 0.0, (self._task + 1) % len(self.TASKS)
        self.update()

    def paintEvent(self, _):
        np = self.np
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        stage = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        p.setBrush(QColor("#050608")); p.setPen(QPen(col("border"), 1)); p.drawRoundedRect(stage, 24, 24)
        p.setClipRect(stage.toRect())
        cx, cy = w / 2, h / 2 - (8 if self.state == "thinking" else 0)
        R = min(w, h) * 0.30 * (1 + 0.1 * self._amp)
        base = QColor(theme.C["err"] if self.state == "error" else theme.C["accent"])
        br, bg, bb = base.red(), base.green(), base.blue()
        glow = 0.5 + 0.5 * math.sin(self.t * 1.2) + self._amp
        g = QRadialGradient(cx, cy, R * 0.7); g.setColorAt(0, QColor(br, bg, bb, int(min(255, 15 * glow + 10)))); g.setColorAt(1, QColor(br, bg, bb, 0))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QPointF(cx, cy), R * 0.7, R * 0.7)
        p.save(); p.translate(cx, cy); p.scale(1, 0.18)                         # equatorial ring
        p.setPen(QPen(QColor(br, bg, bb, int(30 + 15 * glow)), 2.5)); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(0, 0), R * 1.02, R * 1.02); p.restore()
        for pt in self.parts:                                                    # orbiting particles
            px = cx + math.cos(pt["a"]) * pt["r"] * R
            py = cy + pt["yo"] * R * 0.15 + math.sin(pt["a"]) * pt["r"] * R * 0.22
            p.setBrush(QColor(br, bg, bb, int(255 * pt["op"] * (0.6 + 0.4 * math.sin(self.t * 2 + pt["a"]))))); p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(px, py), pt["sz"], pt["sz"])
        # rotate (Y then X), project
        cY, sY, cX, sX = math.cos(self.ry), math.sin(self.ry), math.cos(self.rx), math.sin(self.rx)
        x, y, z = self.pts[:, 0], self.pts[:, 1], self.pts[:, 2]
        x1, z1 = x * cY - z * sY, x * sY + z * cY
        y2, z2 = y * cX - z1 * sX, y * sX + z1 * cX
        order = np.argsort(-z2)
        persp = 5.0
        scale = persp / (persp + z2)
        X, Y = x1 * R * scale + cx, y2 * R * scale + cy
        depth = (z2 + 1) / 2 * 0.85 + 0.15
        gl = np.zeros(self.N)
        for by, _, bw, _ in self.bands:
            gl = np.maximum(gl, np.clip(1 - np.abs(y2 - by) / bw, 0, 1))
        rs = R / 180.0
        warm = QColor(theme.C["warn"])
        for i in order:
            g_, a_ = gl[i], depth[i]
            if self.warm[i]:
                col_, alpha, sz = warm, a_ * 0.5, self.size[i] * scale[i] * 0.9 * rs * 1.4
            elif g_ > 0.82:
                col_, alpha, sz = QColor(255, 255, 255), 1.0, self.size[i] * 2.2 * rs * 1.4
                p.setBrush(QColor(br, bg, bb, 28)); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(X[i], Y[i]), sz * 2.4, sz * 2.4)    # glow halo
            elif g_ > 0.25:
                col_ = QColor(int(br + (255 - br) * g_), int(bg + (255 - bg) * g_), int(bb + (255 - bb) * g_))
                alpha, sz = a_ * (0.5 + 0.5 * g_), self.size[i] * scale[i] * (1 + g_ * 1.5) * rs * 1.4
            else:
                col_, alpha, sz = base, a_ * 0.5, self.size[i] * scale[i] * rs * 1.4
            c2 = QColor(col_); c2.setAlpha(int(max(0, min(255, alpha * 255))))
            p.setBrush(c2); p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(X[i], Y[i]), max(sz, 0.5), max(sz, 0.5))
        for b in self.bands:                                                     # soft scan bands
            wy = cy + b[0] * R
            sg = QLinearGradient(0, wy - b[2] * R * 0.5, 0, wy + b[2] * R * 0.5)
            sg.setColorAt(0, QColor(br, bg, bb, 0)); sg.setColorAt(0.5, QColor(br, bg, bb, 10)); sg.setColorAt(1, QColor(br, bg, bb, 0))
            p.setBrush(sg); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(cx, wy), R * 1.1, max(1.0, b[2] * R * 0.5))
        if self.state == "thinking":                                             # the original's cycling status text
            fade = min(1.0, self._task_t / 0.4, max(0.0, (2.2 - self._task_t) / 0.4))
            p.setPen(QColor(br, bg, bb, int(200 * fade))); p.setFont(theme.font(9.5, mono=True, spacing=1.5))
            p.drawText(QRectF(0, h - 40, w, 24), Qt.AlignCenter, self.TASKS[self._task])


def make_orb(style=None):
    """Create the Home centre visual: Glass (flowing light band in a crystal orb) | Reactor (rings) | Particles | Aura."""
    from Backend import Config
    from .glass import GlassOrb
    style = (style or Config.get("OrbStyle", "Glass")).lower()
    return {"particles": ParticleOrb, "aura": AuraOrb, "reactor": ReactorOrb}.get(style, GlassOrb)()


# ============================================================ data widgets
class Gauge(QWidget):
    """Thin ring gauge with value, label and optional sub-label."""

    def __init__(self, label, color="accent", unit="%", parent=None):
        super().__init__(parent)
        self.label, self.colorkey, self.unit = label, color, unit
        self.value, self._shown, self.sub, self.na = 0.0, 0.0, "", False
        self.compact = False
        self.setMinimumSize(70, 84)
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
        p.setPen(col("text")); p.setFont(theme.font(10.5 if self.compact else 13, True))
        p.drawText(r.adjusted(0, -5 if (self.sub and not self.compact) else 0, 0, 0), Qt.AlignCenter, "N/A" if self.na else f"{self._shown:.0f}{self.unit}")
        if self.sub and not self.compact:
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


class Spinner(QWidget):
    """Small rotating-arc loader. `start()` shows and animates it, `stop()` hides it again (the timer only runs while it is
    visible, so an idle spinner costs nothing).  Use `busy(spinner, widget)` for the common "disable a button while it works" case."""

    def __init__(self, size=18, colorkey="accent", pal=None, parent=None, auto_hide=True, width=2.4):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.colorkey, self.pal, self.auto_hide, self.pen_w = colorkey, pal, auto_hide, width
        self._a = 0
        self._t = QTimer(self); self._t.setInterval(30); self._t.timeout.connect(self._tick)
        if auto_hide:
            self.hide()

    def start(self):
        if not self._t.isActive():
            self._t.start()
        if self.auto_hide:
            self.show()

    def stop(self):
        self._t.stop()
        if self.auto_hide:
            self.hide()

    def running(self):
        return self._t.isActive()

    def _tick(self):
        self._a = (self._a + 12) % 360
        if self.isVisible():
            self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        c = col(self.colorkey, pal=self.pal)
        m = self.pen_w / 2 + 1
        r = QRectF(self.rect()).adjusted(m, m, -m, -m)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 55), self.pen_w))
        p.drawEllipse(r)
        p.setPen(QPen(c, self.pen_w, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, int(-self._a * 16), 100 * 16)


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
