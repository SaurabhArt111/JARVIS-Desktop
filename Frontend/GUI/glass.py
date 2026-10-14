# -*- coding: utf-8 -*-
"""Glass orb - the audio visual used by the Home page and the Dynamic Island.

Inspired by a glass bead holding a flowing, white-hot light band: a dark crystal rim with warm / cool colour fringes,
a ribbon of light that wobbles with two layered waves, RGB-split edges, and a smooth morph between a calm orb and a
wide free-flowing ribbon (louder = wider). Everything is drawn with QPainter - no images, no extra dependencies.

    GlassOrb()                 -> the orb (Home page)
    GlassOrb(ribbon=True)      -> only the wave (Dynamic Island: listening / speaking)

Two looks, chosen automatically from the palette it is drawn on:
  * dark  - light adds up (additive blending): white-hot core, cream / blue sheets, rainbow fringes, a tall haze.
  * light - the same shapes as tinted, iridescent glass on a pale surface (normal blending): deep accent core, violet /
            warm sheets, a clear glass bead with a soft contact shadow. No black backdrop needed.
The band is painted soft (into a small buffer that is scaled up = cheap blur) and only the thin rainbow edge lines are
drawn crisp on top, which is what gives it the volumetric "light through glass" look.
"""
import math
import time

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (QBrush, QColor, QConicalGradient, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient)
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
# translucent sheets that drift across each other: (phase, thickness, wobble, vertical offset in band heights)
_SHEETS = (
    (0.0, 1.00, 1.00, 0.00),      # main sheet: carries the white-hot core
    (2.3, 0.82, 1.30, -0.17),     # cool sheet above it
    (4.6, 0.60, 0.85, 0.15),      # thin warm sheet below
)
_N = 72                                             # samples along the ribbon (smooth enough, cheap)
_U = [-1.0 + 2.0 * i / (_N - 1) for i in range(_N)]
_ENV = [(1 - abs(u) ** 1.7) ** 1.25 for u in _U]    # long, fine, pointed tips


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
        self.stage = stage                            # True = force a dark glass card behind (default: none, the light look handles light themes)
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
        self._buf = None                              # small buffer the soft band is painted into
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
    def _wave_paths(self, cx, cy, half_w, hs, bias, smile, ph=0.0, wb=1.0):
        """One ribbon -> (closed shape, top edge, bottom edge)."""
        t, a = self._t + self._seed + ph, self._amp
        top, bot = [], []
        for u, env in zip(_U, _ENV):
            wob = 0.55 * math.sin(2.2 * u + t * 1.15) + 0.45 * math.sin(3.7 * u - t * 1.75 + 1.3)
            c = env * hs * (0.30 + 1.25 * a) * wob * 0.55 * wb
            c += bias - smile * u * u
            tt = env * hs * (0.07 + 0.46 * a) * (0.78 + 0.22 * math.sin(3.1 * u + t * 1.3 + 0.7))
            tb = env * hs * (0.12 + 0.60 * a) * (0.78 + 0.22 * math.sin(2.6 * u - t * 1.1))
            x = cx + u * half_w
            top.append(QPointF(x, cy + c - tt))
            bot.append(QPointF(x, cy + c + tb))
        tp = QPainterPath(top[0])
        for pt in top[1:]:
            tp.lineTo(pt)
        bp = QPainterPath(bot[0])
        for pt in bot[1:]:
            bp.lineTo(pt)
        shape = QPainterPath(tp)
        for pt in reversed(bot):
            shape.lineTo(pt)
        shape.closeSubpath()
        return shape, tp, bp

    # ------------------------------------------------------------------------------- orb body
    def _paint_orb(self, p, cx, cy, R, alpha, dark):
        p.save()
        p.setOpacity(alpha)
        spin = (self._t * 14) % 360
        a = self._amp
        if dark:
            body = QRadialGradient(cx, cy - R * 0.25, R)
            body.setColorAt(0, QColor(255, 255, 255, 2)); body.setColorAt(0.72, QColor(255, 255, 255, 9)); body.setColorAt(1, QColor(255, 255, 255, 30))
            warm, cool, mid = QColor(255, 170, 105), QColor(105, 165, 255), QColor(255, 255, 255)
            al0, glint = (215, 120), QColor(255, 255, 255, 70 + int(60 * a))
        else:
            sh = QRadialGradient(cx, cy + R * 1.06, R)                         # soft contact shadow under the bead
            sh.setColorAt(0, QColor(40, 55, 95, 46)); sh.setColorAt(1, QColor(40, 55, 95, 0))
            p.save(); p.translate(0, R * 1.06); p.scale(1.0, 0.16); p.translate(0, -R * 1.06)
            p.setPen(Qt.NoPen); p.setBrush(sh); p.drawEllipse(QPointF(cx, cy + R * 1.06), R * 0.95, R * 0.95); p.restore()
            body = QRadialGradient(cx - R * 0.25, cy - R * 0.35, R * 1.25)     # pale glass: bright top-left, cool tint at the edge
            body.setColorAt(0, QColor(255, 255, 255, 235)); body.setColorAt(0.6, QColor(234, 240, 252, 205)); body.setColorAt(1, QColor(168, 186, 224, 190))
            warm, cool, mid = QColor(255, 140, 80), QColor(70, 120, 255), QColor(120, 138, 178)
            al0, glint = (235, 140), QColor(255, 255, 255, 235)
        p.setPen(Qt.NoPen); p.setBrush(body); p.drawEllipse(QPointF(cx, cy), R, R)
        for kk, (rr, wd, al, flip) in enumerate(((R, R * 0.040, al0[0], 0), (R * 0.955, R * 0.022, al0[1], 180))):
            cg = QConicalGradient(cx, cy, (spin * 0.35 + flip) % 360)
            cg.setColorAt(0.00, _rgba(cool, al)); cg.setColorAt(0.20, _rgba(mid, al * 0.45))
            cg.setColorAt(0.50, _rgba(warm, al)); cg.setColorAt(0.74, _rgba(mid, al * 0.55))
            cg.setColorAt(1.00, _rgba(cool, al))
            pen = QPen(QBrush(cg), wd); pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen); p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx - kk * R * 0.012, cy + kk * R * 0.008), rr, rr)
        hl = QPen(glint, R * (0.03 if dark else 0.045)); hl.setCapStyle(Qt.RoundCap)                    # specular glint, top-left
        p.setPen(hl); p.drawArc(QRectF(cx - R * 0.86, cy - R * 0.86, R * 1.72, R * 1.72), int(118 * 16), int(26 * 16))
        p.restore()

    # ------------------------------------------------------------------------------------ the band
    def _paint_band(self, p, w, h, cx, cy, half_w, hs, bias, smile, drift, dark, tint, R):
        a = self._amp
        energy = min(1.0, a * 2.2)
        acc2 = QColor(self._p()["accent2"])
        lo, hi = max(0.03, drift - 0.36), min(0.97, drift + 0.36)
        lg = QLinearGradient(cx - half_w, 0, cx + half_w, 0)
        mode = QPainter.CompositionMode_Plus if dark else QPainter.CompositionMode_SourceOver
        p.setCompositionMode(mode)

        if dark:
            hz = QRadialGradient(0, 0, half_w * 0.8)                           # haze rising above the band
            hz.setColorAt(0, QColor(255, 240, 225, int(80 * self._glow))); hz.setColorAt(0.45, _rgba(tint, 18 * self._glow)); hz.setColorAt(1, _rgba(tint, 0))
            p.save(); p.translate(cx, cy - hs * 0.4); p.scale(1.0, max(0.2, hs * (2.8 + 2.2 * a) / (half_w * 0.8)))
            p.setPen(Qt.NoPen); p.setBrush(hz); p.drawEllipse(QPointF(0, 0), half_w * 0.8, half_w * 0.8); p.restore()
            cols = (                                                           # left / centre / right of every sheet
                ((120, 150, 210, 60), (235, 242, 255, 120), (255, 218, 180, 110)),
                ((85, 140, 255, 90), (150, 195, 255, 115), (190, 215, 255, 0)),
                ((255, 190, 140, 0), (255, 200, 150, 75), (255, 232, 205, 95)),
            )
            edge_cols = ((255, 247, 234), (150, 200, 255), (255, 190, 130))
            edge_alpha = ((6, 13, 30), (6, 13, 24), (5, 9, 16))
        else:
            deep, lite = tint.darker(112), tint.lighter(150)
            cols = (
                ((lite.red(), lite.green(), lite.blue(), 120), (deep.red(), deep.green(), deep.blue(), 215), (acc2.red(), acc2.green(), acc2.blue(), 195)),
                ((90, 190, 255, 130), (tint.red(), tint.green(), tint.blue(), 160), (140, 150, 255, 0)),
                ((255, 170, 110, 0), (255, 160, 110, 140), (255, 120, 170, 160)),
            )
            edge_cols = ((deep.red(), deep.green(), deep.blue()), (70, 170, 255), (255, 140, 120))
            edge_alpha = ((10, 22, 46), (8, 18, 34), (8, 14, 28))

        def tone(c, f=1.0):
            return QColor(c[0], c[1], c[2], int(c[3] * f))

        # 1) the sheets themselves - sharp, drawn straight onto the widget
        built = []
        for i, (ph, thk, wb, bi) in enumerate(_SHEETS):
            f = 1.0 if i == 0 else 0.30 + 0.70 * energy                       # the extra sheets wake up with the voice
            shape, tp, bp = self._wave_paths(cx, cy, half_w, hs * thk, bias + bi * hs * (0.4 + 0.6 * energy), smile, ph, wb)
            cl, cc, cr = cols[i]
            lg.setColorAt(0.0, tone(cl, 0)); lg.setColorAt(lo, tone(cl, f)); lg.setColorAt(drift, tone(cc, f))
            lg.setColorAt(hi, tone(cr, f)); lg.setColorAt(1.0, tone(cr, 0))
            p.setPen(Qt.NoPen); p.setBrush(lg); p.drawPath(shape)
            built.append((shape, tp, bp, f))

        # 2) light pooling along one edge of each sheet - only THIS layer is soft (painted small, scaled up)
        k = 0.5
        bw, bh = max(2, int(w * k)), max(2, int(h * k))
        if self._buf is None or self._buf.width() != bw or self._buf.height() != bh:
            fmt = getattr(QImage, "Format_RGBA64_Premultiplied", QImage.Format_ARGB32_Premultiplied)   # 16-bit: faint layers would band in 8-bit
            self._buf = QImage(bw, bh, fmt)
        self._buf.fill(0)
        q = QPainter(self._buf)
        q.setRenderHint(QPainter.Antialiasing)
        q.scale(k, k)
        q.setCompositionMode(mode)
        eg = QLinearGradient(cx - half_w, 0, cx + half_w, 0)
        for i, edge_i in ((0, 2), (1, 1), (2, 2)):
            col = edge_cols[i]
            for wd, al in zip((hs * 0.30, hs * 0.16, hs * 0.07), edge_alpha[i]):
                kk = al * built[i][3] * (0.6 + 0.8 * self._glow)
                eg.setColorAt(0.0, QColor(col[0], col[1], col[2], 0)); eg.setColorAt(lo, QColor(col[0], col[1], col[2], int(kk * 0.5)))
                eg.setColorAt(drift, QColor(col[0], col[1], col[2], int(kk))); eg.setColorAt(hi, QColor(col[0], col[1], col[2], int(kk * 0.5)))
                eg.setColorAt(1.0, QColor(col[0], col[1], col[2], 0))
                pen = QPen(QBrush(eg), wd); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
                q.setPen(pen); q.setBrush(Qt.NoBrush); q.drawPath(built[i][edge_i])
        q.end()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 0, w, h), self._buf.convertToFormat(QImage.Format_ARGB32_Premultiplied))

        # 3) compact hot core on the main sheet: white on dark, deep accent on light - sharp, clipped to the sheet
        c0, w0 = max(0.2, min(0.8, drift - 0.08)), 0.22
        core = theme.mix(QColor(255, 255, 255), tint, 0.08) if dark else tint.darker(135)
        lg.setColorAt(0.0, _rgba(core, 0)); lg.setColorAt(max(0.01, c0 - w0), _rgba(core, 0)); lg.setColorAt(c0, _rgba(core, 105 if dark else 150))
        lg.setColorAt(min(0.99, c0 + w0), _rgba(core, 0)); lg.setColorAt(1.0, _rgba(core, 0))
        p.save(); p.translate(cx, cy + bias * 0.4); p.scale(1.0, 0.42); p.translate(-cx, -cy - bias * 0.4)
        p.setPen(Qt.NoPen); p.setBrush(lg); p.drawPath(built[0][0]); p.restore()

        # 4) thin rainbow lines on the edges, crisp
        self._paint_fringes(p, cx, half_w, hs, R, built, dark)

    # ---------------------------------------------------------------------------- crisp rainbow edges
    def _paint_fringes(self, p, cx, half_w, hs, R, built, dark):
        d = max(0.5, R * 0.009 * (0.7 + self._amp * 1.4))
        ew = max(0.8, hs * 0.020)
        eg = QLinearGradient(cx - half_w, 0, cx + half_w, 0)
        amp = 120 if dark else 105
        rgb = ((255, 80, 45), (70, 255, 120), (70, 125, 255)) if dark else ((235, 60, 70), (40, 185, 100), (60, 95, 235))
        p.setBrush(Qt.NoBrush)
        for idx, edge_i in ((0, 2), (1, 1)):                               # bottom edge of the main sheet, top edge of the cool one
            path, f = built[idx][edge_i], built[idx][3]
            for dy, (rr, gg, bb) in zip((-d, 0.0, d), rgb):
                eg.setColorAt(0.0, QColor(rr, gg, bb, 0)); eg.setColorAt(0.22, QColor(rr, gg, bb, int(amp * f)))
                eg.setColorAt(0.78, QColor(rr, gg, bb, int(amp * f))); eg.setColorAt(1.0, QColor(rr, gg, bb, 0))
                p.save(); p.translate(0, dy); p.setPen(QPen(QBrush(eg), ew)); p.drawPath(path); p.restore()

    # ------------------------------------------------------------------------------------- paint
    def paintEvent(self, _):
        t0 = time.perf_counter()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        dark = self._is_dark()
        tint = self._tint
        a, m, t = self._amp, self._morph, self._t

        if self.stage:                                 # optional: force a dark glass card behind (off by default)
            r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            rad = r.height() / 2 if (self.ribbon or min(w, h) < 90) else min(26.0, r.height() / 6)
            sg = QLinearGradient(0, r.top(), 0, r.bottom())
            sg.setColorAt(0, QColor(18, 21, 30)); sg.setColorAt(1, QColor(8, 9, 14))
            p.setPen(QPen(_rgba(tint, 70), 1)); p.setBrush(sg); p.drawRoundedRect(r, rad, rad)
            clip = QPainterPath(); clip.addRoundedRect(r, rad, rad)
            p.setClipPath(clip)
            dark = True

        cx, cy = w / 2, h / 2
        if self.ribbon:
            R = h / 2
            half_w, hs = w / 2 * 0.95, h * 0.46
            bias, smile, orb_alpha = 0.0, 0.0, 0.0
        else:
            R = min(w, h) * 0.5 * 0.60 * (1 + 0.018 * math.sin(t * 1.4) + 0.05 * a)
            half_w = min(R * (0.94 + 1.15 * m), w / 2 * 0.96)
            hs = R * 0.46
            bias = R * 0.15 * (1 - m)                  # resting band sits a little low, like the reference
            smile = R * 0.17 * (1 - m)                 # and curves up at its ends
            orb_alpha = max(0.0, 1.0 - 1.15 * max(0.0, m - 0.18))

        # ---- ambient glow
        gr = (min(w, h) * 0.5) if not self.ribbon else w * 0.5
        gl = QRadialGradient(cx, cy, gr)
        ga = (60 if dark else 46) * self._glow
        gl.setColorAt(0, _rgba(tint, ga)); gl.setColorAt(0.55, _rgba(tint, ga * 0.22)); gl.setColorAt(1, _rgba(tint, 0))
        p.setPen(Qt.NoPen); p.setBrush(gl)
        if self.ribbon:                                # a flattened ellipse that fades out inside the widget (no visible box edges)
            p.save(); p.translate(cx, cy); p.scale(1.0, max(0.2, h / max(1.0, w))); p.drawEllipse(QPointF(0, 0), gr, gr); p.restore()
        else:
            p.drawEllipse(QPointF(cx, cy), gr, gr)

        # ---- glass body + double rim
        if orb_alpha > 0.01:
            self._paint_orb(p, cx, cy, R, orb_alpha, dark)

        # ---- the light band: crisp sheets / core / rainbow edges, with only the glow around them painted soft
        drift = 0.5 + 0.18 * math.sin(t * 0.8 + self._seed)
        self._paint_band(p, w, h, cx, cy, half_w, hs, bias, smile, drift, dark, tint, R)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.end()

        self._cost = self._cost * 0.9 + (time.perf_counter() - t0) * 0.1
        want = 33 if self._cost > 0.014 else int(1000 / self._fps_cap)            # slow machine -> 30 fps, stays smooth
        if want != self._interval:
            self._interval = want
            self._timer.setInterval(want)