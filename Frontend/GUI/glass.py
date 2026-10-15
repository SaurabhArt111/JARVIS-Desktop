# -*- coding: utf-8 -*-
"""Glass orb - the audio visual used by the Home page and the Dynamic Island.

Inspired by a glass bead holding a flowing, white-hot light band: a dark crystal rim with warm / cool colour fringes,
a ribbon of light that wobbles with two layered waves, RGB-split edges, and a smooth morph between a calm orb and a
wide free-flowing ribbon (louder = wider). Everything is drawn with QPainter - no images, no extra dependencies.

    GlassOrb()                 -> the orb (Home page)
    GlassOrb(ribbon=True)      -> only the wave (Dynamic Island: listening / speaking)

Both follow the app theme: the accent colours tint the glow, the state colours (error ...) tint the wave, and on a
light theme the orb sits on its own dark glass "stage" so the light-on-dark look always has contrast.
"""
import math
import time

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (QColor, QConicalGradient, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient)
from PyQt5.QtWidgets import QSizePolicy, QWidget

from . import theme

# state: (time speed, base amplitude, base morph, tint palette key)
_STATES = {
    "idle":      (0.45, 0.10, 0.00, "accent"),
    "listening": (1.00, 0.20, 0.30, "accent"),
    "thinking":  (2.30, 0.38, 0.22, "accent2"),
    "speaking":  (1.35, 0.38, 0.62, "accent"),
    "error":     (0.25, 0.04, 0.00, "err"),
}
_N = 72                                             # samples along the ribbon (smooth enough, cheap)
_U = [-1.0 + 2.0 * i / (_N - 1) for i in range(_N)]
_ENV = [(1 - u * u) ** 1.5 for u in _U]             # soft tapering at both tips


def _ease(cur, tgt, dt, k):
    """Frame-rate independent exponential smoothing."""
    return cur + (tgt - cur) * (1.0 - math.exp(-dt * k))


def _rgba(c, a=None):
    return QColor(c.red(), c.green(), c.blue(), c.alpha() if a is None else max(0, min(255, int(a))))


class GlassOrb(QWidget):
    clicked = pyqtSignal()

    def __init__(self, parent=None, ribbon=False, pal=None, interactive=True, stage=None, fps=60):
        super().__init__(parent)
        self.ribbon = ribbon
        self.pal = pal                                # None = follow the live app theme
        self.stage = stage                            # None = auto (only on light palettes), True / False = force
        self.state, self.level = "idle", 0.0
        self._t = 0.0                                 # animation clock (runs faster when "busy")
        self._speed = 0.45
        self._amp = 0.1
        self._morph = 0.0
        self._glow = 0.0
        self._tint = QColor(theme.C["accent"])
        self._last = time.perf_counter()
        self._cost = 0.008                            # moving average of paint time -> adaptive frame rate
        self._interval = int(1000 / fps)
        self._fps_cap = fps
        self._seed = (id(self) % 97) * 0.37
        if interactive:
            self.setCursor(Qt.PointingHandCursor)
        self._interactive = interactive
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        if not ribbon:
            self.setMinimumSize(220, 220)
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)

    # ------------------------------------------------------------ public API (same as the other orbs)
    def set_state(self, s):
        if s in _STATES:
            self.state = s

    def set_level(self, v):
        self.level = max(self.level * 0.6, v) if v > self.level else self.level * 0.85 + v * 0.15

    def mouseReleaseEvent(self, e):
        if self._interactive and e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    # ---------------------------------------------------------------------------------- lifecycle
    def showEvent(self, e):
        self._last = time.perf_counter()
        self._timer.start(self._interval)
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    # ----------------------------------------------------------------------------------- palette
    def _p(self):
        return self.pal or theme.C

    def _is_dark(self):
        return theme.dark if self.pal is None else QColor(self.pal["bg"]).lightness() < 128

    def _tick(self):
        if not self.isVisible():
            return
        now = time.perf_counter()
        dt = min(0.05, max(0.001, now - self._last))
        self._last = now
        speed, base_amp, base_morph, key = _STATES.get(self.state, _STATES["idle"])
        lv = min(1.0, self.level)
        if self.state == "listening":
            amp_t, morph_t = base_amp + 0.85 * lv, base_morph + 0.55 * lv
        elif self.state == "speaking":                # no live TTS level, so a lively synthetic rhythm
            beat = 0.5 + 0.5 * math.sin(self._t * 5.5) * math.sin(self._t * 2.3 + 1.0)
            amp_t, morph_t = base_amp + 0.3 * beat, base_morph + 0.12 * beat
        else:
            amp_t, morph_t = base_amp, base_morph
        if self.ribbon:
            morph_t = 1.0
        self._amp = _ease(self._amp, amp_t, dt, 14 if amp_t > self._amp else 5)
        self._morph = _ease(self._morph, morph_t, dt, 3.2)
        self._speed = _ease(self._speed, speed, dt, 3.0)
        self._glow = _ease(self._glow, 0.35 + 0.65 * self._amp, dt, 4)
        self._t += dt * self._speed
        self._tint = theme.mix(self._tint, QColor(self._p()[key]), 1.0 - math.exp(-dt * 6))
        self.level *= math.exp(-dt * 2.6)
        self.update()

    # ------------------------------------------------------------------------------------ geometry
    def _wave_paths(self, cx, cy, half_w, hs, bias, smile):
        """Two edges of the ribbon -> one closed path, plus the centre line for the highlight."""
        t, a = self._t + self._seed, self._amp
        top, bot = [], []
        for u, env in zip(_U, _ENV):
            wob = 0.55 * math.sin(2.2 * u + t * 1.15) + 0.45 * math.sin(3.7 * u - t * 1.75 + 1.3)
            c = env * hs * (0.30 + 1.25 * a) * wob * 0.55
            c += bias - smile * u * u
            tt = env * hs * (0.07 + 0.46 * a) * (0.78 + 0.22 * math.sin(3.1 * u + t * 1.3 + 0.7))
            tb = env * hs * (0.12 + 0.60 * a) * (0.78 + 0.22 * math.sin(2.6 * u - t * 1.1))
            x = cx + u * half_w
            top.append(QPointF(x, cy + c - tt))
            bot.append(QPointF(x, cy + c + tb))
        path = QPainterPath(top[0])
        for pt in top[1:]:
            path.lineTo(pt)
        for pt in reversed(bot):
            path.lineTo(pt)
        path.closeSubpath()
        return path

    # ------------------------------------------------------------------------------------- paint
    def paintEvent(self, _):
        t0 = time.perf_counter()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pal = self._p()
        dark = self._is_dark()
        tint = self._tint
        a, m, t = self._amp, self._morph, self._t

        use_stage = self.stage if self.stage is not None else (not dark)
        if use_stage:                                  # light theme: the glass bead needs a dark backdrop
            r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            rad = r.height() / 2 if (self.ribbon or min(w, h) < 90) else min(26.0, r.height() / 6)
            sg = QLinearGradient(0, r.top(), 0, r.bottom())
            sg.setColorAt(0, QColor(18, 21, 30)); sg.setColorAt(1, QColor(8, 9, 14))
            p.setPen(QPen(_rgba(tint, 70), 1)); p.setBrush(sg); p.drawRoundedRect(r, rad, rad)
            clip = QPainterPath(); clip.addRoundedRect(r, rad, rad)
            p.setClipPath(clip)

        if self.ribbon:
            cx, cy = w / 2, h / 2
            R = h / 2
            half_w = w / 2 * 0.95
            hs = h * 0.46
            bias, smile = 0.0, 0.0
            orb_alpha = 0.0
        else:
            cx, cy = w / 2, h / 2
            R = min(w, h) * 0.5 * 0.60 * (1 + 0.018 * math.sin(t * 1.4) + 0.05 * a)
            half_w = min(R * (0.94 + 1.15 * m), w / 2 * 0.96)
            hs = R * 0.46
            bias = R * 0.15 * (1 - m)                  # resting band sits a little low, like the reference
            smile = R * 0.17 * (1 - m)                 # and curves up at its ends
            orb_alpha = max(0.0, 1.0 - 1.15 * max(0.0, m - 0.18))

        # ---- ambient glow
        gr = (min(w, h) * 0.5) if not self.ribbon else max(w, h) * 0.5
        gl = QRadialGradient(cx, cy, gr)
        ga = (60 if dark else 80) * self._glow
        gl.setColorAt(0, _rgba(tint, ga)); gl.setColorAt(0.55, _rgba(tint, ga * 0.22)); gl.setColorAt(1, _rgba(tint, 0))
        p.setPen(Qt.NoPen); p.setBrush(gl)
        if self.ribbon:
            p.drawRect(self.rect())
        else:
            p.drawEllipse(QPointF(cx, cy), gr, gr)

        # ---- glass body + double rim with warm / cool fringes
        if orb_alpha > 0.01:
            p.save()
            p.setOpacity(orb_alpha)
            body = QRadialGradient(cx, cy - R * 0.25, R)
            body.setColorAt(0, QColor(255, 255, 255, 2)); body.setColorAt(0.72, QColor(255, 255, 255, 9)); body.setColorAt(1, QColor(255, 255, 255, 30))
            p.setPen(Qt.NoPen); p.setBrush(body); p.drawEllipse(QPointF(cx, cy), R, R)
            spin = (t * 14) % 360
            warm, cool = QColor(255, 170, 105), QColor(105, 165, 255)
            for k, (rr, wd, al, flip) in enumerate(((R, R * 0.040, 215, 0), (R * 0.955, R * 0.022, 120, 180))):
                cg = QConicalGradient(cx, cy, (spin * 0.35 + flip) % 360)
                cg.setColorAt(0.00, _rgba(cool, al)); cg.setColorAt(0.20, QColor(255, 255, 255, int(al * 0.45)))
                cg.setColorAt(0.50, _rgba(warm, al)); cg.setColorAt(0.74, QColor(255, 255, 255, int(al * 0.55)))
                cg.setColorAt(1.00, _rgba(cool, al))
                pen = QPen(cg, wd); pen.setCapStyle(Qt.RoundCap)
                p.setPen(pen); p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx - k * R * 0.012, cy + k * R * 0.008), rr, rr)
            hl = QPen(QColor(255, 255, 255, 70 + int(60 * a)), R * 0.03); hl.setCapStyle(Qt.RoundCap)       # specular glint, top-left
            p.setPen(hl); p.drawArc(QRectF(cx - R * 0.86, cy - R * 0.86, R * 1.72, R * 1.72), int(118 * 16), int(26 * 16))
            p.restore()

        # ---- the light band
        path = self._wave_paths(cx, cy, half_w, hs, bias, smile)
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        haze = QRadialGradient(cx, cy, half_w)                                  # soft vertical haze around the band
        haze.setColorAt(0, _rgba(tint, 38 * self._glow)); haze.setColorAt(1, _rgba(tint, 0))
        p.save(); p.translate(cx, cy); p.scale(1.0, max(0.25, hs * (1.4 + a) / half_w)); p.translate(-cx, -cy)
        p.setPen(Qt.NoPen); p.setBrush(haze); p.drawEllipse(QPointF(cx, cy), half_w, half_w); p.restore()
        bg_ = QLinearGradient(cx - half_w, 0, cx + half_w, 0)                   # bloom fades out toward both tips
        for wd, al in ((hs * 0.95, 5), (hs * 0.66, 7), (hs * 0.42, 10), (hs * 0.22, 15)):
            k = al * (0.5 + self._glow)
            bg_.setColorAt(0.0, _rgba(tint, 0)); bg_.setColorAt(0.25, _rgba(tint, k)); bg_.setColorAt(0.5, _rgba(tint, k))
            bg_.setColorAt(0.75, _rgba(tint, k)); bg_.setColorAt(1.0, _rgba(tint, 0))
            pen = QPen(bg_, wd); pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(path)

        drift = 0.5 + 0.18 * math.sin(t * 0.8 + self._seed)
        lg = QLinearGradient(cx - half_w, 0, cx + half_w, 0)
        lo, hi = max(0.02, drift - 0.34), min(0.98, drift + 0.34)

        def band(color, alpha):
            lg.setColorAt(0.0, _rgba(color, 0)); lg.setColorAt(lo, _rgba(color, alpha * 0.30))
            lg.setColorAt(drift, _rgba(color, alpha)); lg.setColorAt(hi, _rgba(color, alpha * 0.30)); lg.setColorAt(1.0, _rgba(color, 0))
            return lg

        d = max(0.6, R * 0.016 * (0.6 + a * 1.6))                                # RGB split grows with energy
        p.setPen(Qt.NoPen)
        for dx, dy, c in ((-d, -d * 0.7, QColor(255, 80, 40)), (0, 0, QColor(70, 255, 110)), (d, d * 0.8, QColor(60, 110, 255))):
            p.save(); p.translate(dx, dy); p.setBrush(band(c, 175)); p.drawPath(path); p.restore()
        p.save()                                                                 # white-hot core: the band squeezed vertically
        p.translate(cx, cy); p.scale(1.0, 0.55); p.translate(-cx, -cy)
        white = QColor(255, 255, 255)
        p.setBrush(band(_rgba(theme.mix(white, tint, 0.10), 255), 235)); p.drawPath(path); p.restore()
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.end()

        self._cost = self._cost * 0.9 + (time.perf_counter() - t0) * 0.1
        want = 33 if self._cost > 0.014 else int(1000 / self._fps_cap)            # slow machine -> 30 fps, stays smooth
        if want != self._interval:
            self._interval = want
            self._timer.setInterval(want)
