# -*- coding: utf-8 -*-
"""What the Dynamic Island shows while Jarvis listens (and thinks) in the "Bar" look.

    [ mic orb ]  Listening…  [ live voice bars ]

* The orb breathes with your voice: a soft halo grows with the microphone level and a ring ripples out every beat. While thinking it turns into a spinner.
* "Listening" carries a slow light sweep and three dots that count up, so the bar is alive even in a silent room.
* The bars on the right are a real level meter: they rise and fall with the loudness of what the microphone hears, shaped like a voice envelope
  (tallest in the middle). While thinking they become a calm travelling wave.
Everything is drawn with QPainter (no images) and only animates while it is visible. The island also paints a gentle aurora along its own rim
while this bar is up (see island.py), driven by the same level.
"""
import math
import time

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QBrush, QColor, QConicalGradient, QFontMetrics, QLinearGradient, QPainter, QPen, QRadialGradient
from PyQt5.QtWidgets import QWidget

from . import icons, theme

BARS = 13
BAR_W, BAR_GAP = 3.0, 3.6


def _lighter(c: QColor, k: float) -> QColor:
    return QColor(min(255, int(c.red() + (255 - c.red()) * k)), min(255, int(c.green() + (255 - c.green()) * k)),
                  min(255, int(c.blue() + (255 - c.blue()) * k)), c.alpha())


def _darker(c: QColor, k: float) -> QColor:
    return QColor(int(c.red() * (1 - k)), int(c.green() * (1 - k)), int(c.blue() * (1 - k)), c.alpha())


def _alpha(c: QColor, a: float) -> QColor:
    return QColor(c.red(), c.green(), c.blue(), max(0, min(255, int(a))))


def paint_rim(p, path, center, a1, a2, phase, glow, thinking=False):
    """The aurora around the island's own edge while Jarvis listens / thinks: a soft colour that circles the outline - calm at rest, brighter and
    stronger with the loudness of your voice (`glow` 0..1). Used by the island and by the Customize preview."""
    g = QConicalGradient(center, -(phase * (70 if thinking else 38)) % 360)
    k = 0.30 + 0.70 * max(0.0, min(1.0, glow))
    hot = QColor(255, 255, 255, int(110 * k))
    for stop, c in ((0.0, a1), (0.22, a2), (0.5, a1), (0.72, a2), (1.0, a1)):
        cc = QColor(c)
        cc.setAlpha(int(40 + 190 * k))
        g.setColorAt(stop, cc)
    g.setColorAt(0.11, hot)
    g.setColorAt(0.61, hot)
    p.save()
    p.setBrush(Qt.NoBrush)
    for width, alpha in ((7.0, 0.10), (4.0, 0.22), (1.6, 0.9)):           # a wide faint halo under a thin bright core
        pen = QPen(QBrush(g), width)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setOpacity(alpha * (0.55 + 0.45 * k))
        p.setPen(pen)
        p.drawPath(path)
    p.restore()


class ListenBar(QWidget):
    def __init__(self, pal, w, h, state="listening", text="Listening", accent=None, parent=None):
        super().__init__(parent)
        self.pal = pal
        self.state = state
        self.text = text
        self.accent = QColor(accent) if accent is not None else QColor(pal["accent2" if state == "thinking" else "accent"])
        self._lvl = 0.0                      # smoothed microphone level 0..1
        self._target = 0.0
        self._t0 = time.perf_counter()
        self._last = self._t0
        self._phase = 0.0
        self.setFixedSize(int(w), int(h))
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._glyph = None
        self._glyph_key = None

    # ------------------------------------------------------------------ public
    def set_level(self, v: float):
        self._target = max(0.0, min(1.0, float(v) * 1.6))        # microphone levels are small: lift them a little

    def level(self) -> float:
        return self._lvl

    def set_state(self, state: str):
        self.state = state

    def setText(self, text: str):
        self.text = text
        self.update()

    # ------------------------------------------------------------------ animation
    def showEvent(self, e):
        self._last = time.perf_counter()
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self):
        now = time.perf_counter()
        dt = min(0.1, now - self._last)
        self._last = now
        self._phase += dt
        k = 14.0 if self._target > self._lvl else 5.0            # fast attack, gentle release
        self._lvl += (self._target - self._lvl) * (1.0 - math.exp(-dt * k))
        self._target *= math.exp(-dt * 3.0)                      # no new level for a moment (muted / paused) -> fall back to calm
        self.update()

    # ------------------------------------------------------------------ painting
    def _orb_geometry(self):
        r = min(15.0, self.height() * 0.30)
        return QPointF(8 + r + 4, self.height() / 2.0), r

    def _bars_rect(self):
        w = BARS * BAR_W + (BARS - 1) * BAR_GAP
        return QRectF(self.width() - 10 - w, 0, w, self.height())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = self.accent
        (self._paint_thinking_orb if self.state == "thinking" else self._paint_orb)(p, c)
        self._paint_text(p)
        self._paint_bars(p, c)

    def _paint_orb(self, p, c):
        ctr, r = self._orb_geometry()
        lvl, ph = self._lvl, self._phase
        # ripple ring: one every ~1.3 s, stronger with sound
        t = (ph * 0.77) % 1.0
        p.setPen(QPen(_alpha(c, 150 * (1 - t) * (0.35 + lvl)), 1.4))
        p.setBrush(Qt.NoBrush)
        rr = r * (1.05 + 0.95 * t)
        p.drawEllipse(ctr, rr, rr)
        # halo
        hr = r * (1.55 + 0.85 * lvl)
        halo = QRadialGradient(ctr, hr)
        halo.setColorAt(0.0, _alpha(c, 95 + 70 * lvl))
        halo.setColorAt(0.55, _alpha(c, 34 + 30 * lvl))
        halo.setColorAt(1.0, _alpha(c, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(ctr, hr, hr)
        # glass core
        rc = r * (1.0 + 0.07 * lvl + 0.02 * math.sin(ph * 3.1))
        core = QRadialGradient(QPointF(ctr.x() - rc * 0.32, ctr.y() - rc * 0.38), rc * 1.35)
        core.setColorAt(0.0, _lighter(c, 0.55))
        core.setColorAt(0.5, c)
        core.setColorAt(1.0, _darker(c, 0.38))
        p.setBrush(core)
        p.drawEllipse(ctr, rc, rc)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(ctr, rc - 0.5, rc - 0.5)
        self._draw_glyph(p, ctr, "mic", int(rc * 1.05))

    def _paint_thinking_orb(self, p, c):
        ctr, r = self._orb_geometry()
        ph = self._phase
        p.setPen(Qt.NoPen)
        halo = QRadialGradient(ctr, r * 1.7)
        halo.setColorAt(0.0, _alpha(c, 70))
        halo.setColorAt(1.0, _alpha(c, 0))
        p.setBrush(halo)
        p.drawEllipse(ctr, r * 1.7, r * 1.7)
        box = QRectF(ctr.x() - r, ctr.y() - r, 2 * r, 2 * r)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(_alpha(c, 55), 3.0))
        p.drawEllipse(box)
        pen = QPen(_lighter(c, 0.25), 3.2, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        start = int(-(ph * 330) % 360 * 16)
        p.drawArc(box, start, 110 * 16)
        p.setPen(Qt.NoPen)
        k = 0.5 + 0.5 * math.sin(ph * 4.2)
        p.setBrush(_alpha(_lighter(c, 0.3), 140 + 100 * k))
        p.drawEllipse(ctr, 2.6 + 1.2 * k, 2.6 + 1.2 * k)

    def _draw_glyph(self, p, ctr, name, size):
        size = max(10, int(size))
        key = (name, size)
        if self._glyph_key != key:
            try:
                self._glyph = icons.pixmap(name, "#FFFFFF", size, 2.2)
            except Exception:
                self._glyph = None
            self._glyph_key = key
        if self._glyph is not None and not self._glyph.isNull():
            p.drawPixmap(int(ctr.x() - self._glyph.width() / (2 * self._glyph.devicePixelRatio())),
                         int(ctr.y() - self._glyph.height() / (2 * self._glyph.devicePixelRatio())), self._glyph)

    def _paint_text(self, p):
        ctr, r = self._orb_geometry()
        x0 = ctr.x() + r + 16
        x1 = self._bars_rect().left() - 12
        if x1 - x0 < 30:
            return
        f = theme.font(11.5, True) if self.state == "listening" else theme.font(10.5, False)
        p.setFont(f)
        fm = QFontMetrics(f)
        txt = self.text if self.state == "thinking" else self.text.rstrip("….")
        txt = fm.elidedText(txt, Qt.ElideRight, int(x1 - x0 - (30 if self.state == "listening" else 0)))
        tw = fm.horizontalAdvance(txt)
        base = QColor(self.pal["text"] if self.state == "listening" else self.pal["muted"])
        cy = self.height() / 2.0
        box = QRectF(x0, 0, tw + 2, self.height())
        if self.state == "listening":                        # a slow light sweep across the word
            sweep = (self._phase * 0.55) % 1.6 - 0.3
            g = QLinearGradient(box.left(), 0, box.right(), 0)
            lo, hi = max(0.0, sweep - 0.18), min(1.0, sweep + 0.18)
            mid = max(lo, min(hi, sweep))
            hot = _alpha(_lighter(self.accent, 0.7), 255)
            g.setColorAt(0.0, _alpha(base, 215))
            if hi > lo:
                g.setColorAt(lo, _alpha(base, 215))
                g.setColorAt(mid, hot)
                g.setColorAt(hi, _alpha(base, 215))
            g.setColorAt(1.0, _alpha(base, 215))
            p.setPen(QPen(g, 1))
        else:
            p.setPen(base)
        p.drawText(box, Qt.AlignVCenter | Qt.AlignLeft, txt)
        if self.state == "listening":                        # …three dots that count up
            for i in range(3):
                k = max(0.0, math.sin(self._phase * 3.2 - i * 0.95))
                p.setPen(Qt.NoPen)
                p.setBrush(_alpha(base, 70 + 185 * k))
                p.drawEllipse(QPointF(box.left() + tw + 7 + i * 7.5, cy + fm.height() * 0.22 - 2 * k), 1.7, 1.7)

    def _paint_bars(self, p, c):
        rect = self._bars_rect()
        n = BARS
        cy = self.height() / 2.0
        max_h = self.height() * 0.62
        min_h = 3.0
        lvl, ph = self._lvl, self._phase
        p.setPen(Qt.NoPen)
        for i in range(n):
            env = math.sin(math.pi * (i + 0.5) / n) ** 0.85            # voice envelope: tallest in the middle
            if self.state == "listening":
                wob = 0.55 + 0.45 * math.sin(ph * 5.1 + i * 0.78 + 1.6 * math.sin(ph * 1.3 + i))
                amp = min(1.0, 0.07 + lvl * 1.15) * env * wob
            else:
                amp = 0.5 * env * (0.5 + 0.5 * math.sin(ph * 4.0 - i * 0.55))
            h = min_h + (max_h - min_h) * amp
            x = rect.left() + i * (BAR_W + BAR_GAP)
            top, bot = cy - h / 2.0, cy + h / 2.0
            g = QLinearGradient(0, top, 0, bot)
            g.setColorAt(0.0, _lighter(c, 0.45))
            g.setColorAt(0.5, c)
            g.setColorAt(1.0, _lighter(c, 0.2))
            p.setBrush(g)
            p.drawRoundedRect(QRectF(x, top, BAR_W, h), BAR_W / 2, BAR_W / 2)
