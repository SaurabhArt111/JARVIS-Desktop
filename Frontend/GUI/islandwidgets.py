# -*- coding: utf-8 -*-
"""The four widgets from the island design: Music, Reminder calendar, Hardware monitor and Weather.

Each panel is a plain QWidget with a fixed, designed size. `bare=True` (inside the island, which already is the dark card) draws
only the content; `bare=False` (inside a chat bubble) adds its own rounded dark card. They are live: the music panel follows the
real track, position and loudness, the hardware panel samples every second, the calendar marks days that have reminders.

    build(card, pal, bare) -> QWidget | None      for card types: music | calendar | system | weather
    BeatModel                                      real-loudness equaliser maths shared with the idle island
"""
import calendar as _cal
import datetime as dt
import math
import random
import threading
import time

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PyQt5.QtWidgets import QSizePolicy, QWidget

from . import icons, theme

WARM, RED = "#F5A524", "#F0524A"


def _a(c, a):
    c = QColor(c)
    return QColor(c.red(), c.green(), c.blue(), max(0, min(255, int(a))))


def _tile(p, r, pal, radius=14):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 14))
    p.drawRoundedRect(r, radius, radius)


# =============================================================================================== beat maths
class BeatModel:
    """Bars tall in the middle and tapering to the sides (as in the design), driven by the REAL output loudness
    (Backend.NowPlaying.meter). Without a loudness reading it falls back to a calm synthetic rhythm while music plays."""

    def __init__(self, n=44):
        self.n = n
        self.v = [0.0] * n
        self.ph = [random.random() * 6.28 for _ in range(n)]
        self.fr = [2.2 + random.random() * 3.4 for _ in range(n)]
        self.t = 0.0
        self.peak = 0.0

    def step(self, dt_, playing: bool):
        from Backend import NowPlaying
        self.t += dt_
        m = NowPlaying.meter
        if playing and m.ok:
            lvl = min(1.0, m.value * 1.6) ** 0.8
        elif playing:
            lvl = 0.35 + 0.30 * abs(math.sin(self.t * 3.1) * math.sin(self.t * 1.3 + 0.8))
        else:
            lvl = 0.0
        self.peak += (lvl - self.peak) * min(1.0, dt_ * (22 if lvl > self.peak else 7))
        for i in range(self.n):
            u = abs(i / (self.n - 1) * 2 - 1)
            env = 1.0 - 0.80 * u ** 1.25
            wob = 0.55 + 0.45 * abs(math.sin(self.t * self.fr[i] + self.ph[i]))
            tgt = (0.05 + 0.95 * self.peak * wob) * env if playing else 0.04 * env
            self.v[i] += (tgt - self.v[i]) * min(1.0, dt_ * (26 if tgt > self.v[i] else 9))
        return self.v


class BeatWave(QWidget):
    """The equaliser as a widget (music panel). Starts / stops the loudness meter with its visibility."""

    def __init__(self, color, parent=None, n=36, bar=2.4):
        super().__init__(parent)
        self.model, self.color, self.bar = BeatModel(n), QColor(color), bar
        self.playing = False
        self._last = time.perf_counter()
        self._timer = QTimer(self); self._timer.timeout.connect(self._tick)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def showEvent(self, e):
        from Backend import NowPlaying
        NowPlaying.meter.acquire()
        self._last = time.perf_counter()
        self._timer.start(33)
        super().showEvent(e)

    def hideEvent(self, e):
        from Backend import NowPlaying
        NowPlaying.meter.release()
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self):
        now = time.perf_counter()
        self.model.step(min(0.08, now - self._last), self.playing)
        self._last = now
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        n = self.model.n
        gap = w / n
        p.setPen(QPen(self.color, self.bar, Qt.SolidLine, Qt.RoundCap))
        for i, v in enumerate(self.model.v):
            x = gap * (i + 0.5)
            hh = max(1.2, v * h * 0.5)
            p.drawLine(QPointF(x, h / 2 - hh), QPointF(x, h / 2 + hh))


# =================================================================================================== base
class Panel(QWidget):
    def __init__(self, pal, bare, size, parent=None):
        super().__init__(parent)
        self.pal, self.bare = pal, bare
        self._size = QSize(*size)
        self.setFixedSize(self._size)
        self.accent = QColor(pal["accent"])

    def sizeHint(self):
        return self._size

    def paintEvent(self, _):
        if not self.bare:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            g = QLinearGradient(0, 0, 0, r.height())
            g.setColorAt(0, QColor("#17191C")); g.setColorAt(1, QColor("#0D0F11"))
            p.setBrush(g); p.setPen(QPen(QColor(255, 255, 255, 22), 1)); p.drawRoundedRect(r, 24, 24)
        self.paint_content(self.rect())

    def paint_content(self, rect):
        pass

    # tiny helpers
    def text(self, p, rect, s, size, color, bold=False, align=Qt.AlignLeft | Qt.AlignVCenter, mono=False):
        p.setPen(QColor(color)); p.setFont(theme.font(size, bold, mono=mono))
        p.drawText(rect, int(align), s)

    def icon(self, p, name, color, x, y, size, stroke=2.0):
        p.drawPixmap(int(x), int(y), icons.pixmap(name, QColor(color).name(), size, stroke))


# =================================================================================================== music
def _fmt(s):
    s = max(0, int(s))
    return f"{s // 60}:{s % 60:02d}"


class MusicPanel(Panel):
    """Cover, title, app, live beat wave, seek bar and prev / play-pause / next - as in the design."""
    controlled = pyqtSignal(str)

    def __init__(self, card=None, pal=None, bare=True, parent=None):
        super().__init__(pal or theme.C, bare, (448, 186), parent)
        self.track = None
        self._cover = None
        self._cover_key = None
        self._drag = None
        self._pos_at = (0.0, time.time())
        self._hot = None
        self.wave = BeatWave(self.accent, self, n=34)
        self.wave.setGeometry(318, 22, 112, 48)
        self._set_from_card(card or {})
        self._timer = QTimer(self); self._timer.timeout.connect(self.update); self._timer.start(250)
        self.setMouseTracking(True)

    def _set_from_card(self, c):
        from Backend.NowPlaying import Track
        self.track = Track(title=c.get("title", ""), artist=c.get("artist", ""), app=c.get("app", ""), status=c.get("status", "stopped"),
                           position=c.get("position", 0.0), duration=c.get("duration", 0.0))
        self.wave.playing = self.track.playing

    def set_track(self, tr):
        self.track = tr
        self.wave.playing = tr.playing
        if tr.thumb and tr.thumb != self._cover_key:
            pm = QPixmap()
            if pm.loadFromData(tr.thumb):
                self._cover, self._cover_key = pm, tr.thumb
        elif not tr.thumb:
            self._cover, self._cover_key = None, None
        self.update()

    # ---- geometry
    def _bar(self):
        return QRectF(52, 112, 344, 6)

    def _btn(self, k):
        return {"prev": QRectF(120, 128, 46, 46), "play": QRectF(186, 124, 56, 56), "next": QRectF(262, 128, 46, 46)}[k]

    def paint_content(self, rect):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        tr, acc = self.track, self.accent
        # cover
        cr = QRectF(24, 22, 76, 76)
        path = QPainterPath(); path.addRoundedRect(cr, 17, 17)
        if self._cover is not None:
            p.save(); p.setClipPath(path)
            sc = self._cover.scaled(76, 76, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap(int(cr.x() + (76 - sc.width()) / 2), int(cr.y() + (76 - sc.height()) / 2), sc); p.restore()
        else:
            g = QLinearGradient(cr.topLeft(), cr.bottomRight()); g.setColorAt(0, acc.lighter(115)); g.setColorAt(1, acc.darker(120))
            p.fillPath(path, g)
            p.setBrush(_a("#000000", 38)); p.setPen(Qt.NoPen); p.drawEllipse(cr.center(), 25, 25)
            p.setBrush(_a(acc.lighter(130), 255)); p.drawEllipse(cr.center(), 16, 16)
            p.setBrush(_a("#000000", 70)); p.drawEllipse(cr.center(), 8, 8)
        badge = QRectF(cr.right() - 17, cr.bottom() - 17, 23, 23)                # little play badge
        p.setBrush(QColor("#1A1A1C")); p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.drawEllipse(badge)
        self.icon(p, "pause" if tr.playing else "play", "#FFFFFF", badge.x() + 5.5, badge.y() + 5.5, 12, 2.4)
        # text
        title = tr.title or "Nothing playing"
        self.text(p, QRectF(116, 32, 196, 28), p.fontMetrics().elidedText(title, Qt.ElideRight, 196) if False else title, 13, "#F2F2F4", True)
        sub = (tr.artist + ("  ·  " if tr.artist and tr.app else "") + tr.app) if (tr.artist or tr.app) else "Play something to see it here"
        self.text(p, QRectF(116, 58, 196, 22), sub, 9.5, "#A3A3AA")
        # progress
        pos = tr.live_position() if self._drag is None else self._drag
        dur = tr.duration or 0
        self.text(p, QRectF(18, 104, 32, 22), _fmt(pos), 8.5, "#B8B8BE", align=Qt.AlignRight | Qt.AlignVCenter)
        self.text(p, QRectF(400, 104, 42, 22), "-" + _fmt(dur - pos) if dur else "--:--", 8.5, "#B8B8BE")
        bar = self._bar()
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 52)); p.drawRoundedRect(bar, 3, 3)
        frac = max(0.0, min(1.0, pos / dur)) if dur else 0.0
        p.setBrush(acc); p.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * frac, bar.height()), 3, 3)
        if dur:
            p.setBrush(QColor("#FFFFFF")); p.setPen(QPen(acc, 2.4)); p.drawEllipse(QPointF(bar.x() + bar.width() * frac, bar.center().y()), 7.5, 7.5)
        # controls
        for k, ic, sz in (("prev", "skip-back", 18), ("play", "pause" if tr.playing else "play", 24), ("next", "skip-forward", 18)):
            r = self._btn(k)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 60 if self._hot == k else (40 if k == "play" else 30)))
            p.drawEllipse(r)
            self.icon(p, ic, "#FFFFFF", r.center().x() - sz / 2, r.center().y() - sz / 2, sz, 2.4 if k != "play" else 2.6)

    # ---- interaction
    def _pos_to_sec(self, x):
        bar = self._bar()
        return max(0.0, min(1.0, (x - bar.x()) / bar.width())) * (self.track.duration or 0)

    def mouseMoveEvent(self, e):
        k = next((k for k in ("prev", "play", "next") if self._btn(k).contains(e.pos())), None)
        if k != self._hot:
            self._hot = k
            self.setCursor(Qt.PointingHandCursor if k else Qt.ArrowCursor)
        if self._drag is not None:
            self._drag = self._pos_to_sec(e.x())
            self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.track.duration and self._bar().adjusted(-10, -12, 10, 12).contains(e.pos()):
            self._drag = self._pos_to_sec(e.x())
            self.update()
            e.accept()
            return
        e.ignore()

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            sec, self._drag = self._drag, None
            self._send("seek", sec)
            self.track.position, self.track.stamp = sec, time.time()
            return
        for k, act in (("prev", "previous"), ("play", "toggle"), ("next", "next")):
            if self._btn(k).contains(e.pos()):
                self._send(act)
                if act == "toggle":
                    self.track.status = "paused" if self.track.playing else "playing"
                    self.track.position, self.track.stamp = self.track.live_position(), time.time()
                    self.wave.playing = self.track.playing
                self.controlled.emit(act)
                self.update()
                return
        e.ignore()

    def mouseDoubleClickEvent(self, e):
        e.accept()                         # (the island treats a double-click on the background as "open the app")

    @staticmethod
    def _send(action, value=0.0):
        def work():
            from Backend import NowPlaying, SystemControl as SC
            if not NowPlaying.control(action, value) and action != "seek":
                SC.media({"toggle": "playpause", "previous": "prev", "next": "next"}.get(action, "playpause"))
        threading.Thread(target=work, daemon=True).start()


# ============================================================================================== calendar
class CalendarPanel(Panel):
    def __init__(self, card=None, pal=None, bare=True, parent=None):
        card = card or {}
        self.items = card.get("items") or []
        self.marks = set(card.get("marks") or [])
        h = 206 + (34 if self.items else 0)
        super().__init__(pal or theme.C, bare, (500, h), parent)
        try:
            self.day = dt.date.fromisoformat(card.get("date", "")[:10])
        except ValueError:
            self.day = dt.date.today()

    def paint_content(self, rect):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        acc = self.accent
        d = self.day
        left = QRectF(14, 14, 152, 178)
        _tile(p, left, self.pal, 18)
        self.text(p, QRectF(left.x(), left.y() + 12, left.width(), 22), d.strftime("%B"), 12, acc.name(), True, Qt.AlignCenter)
        self.text(p, QRectF(left.x(), left.y() + 33, left.width(), 18), str(d.year), 9.5, "#8E8E96", False, Qt.AlignCenter)
        p.setPen(QColor("#FFFFFF")); f = theme.font(46, True); f.setWeight(QFont.Bold); p.setFont(f)
        p.drawText(QRectF(left.x(), left.y() + 50, left.width(), 80), Qt.AlignCenter, str(d.day))
        self.text(p, QRectF(left.x(), left.bottom() - 34, left.width(), 22), d.strftime("%A"), 11, "#8E8E96", True, Qt.AlignCenter)
        # grid
        gx, gy, cw, ch = 182, 14, 44.5, 26
        for i, l in enumerate("SMTWTFS"):
            self.text(p, QRectF(gx + i * cw, gy, cw, ch), l, 10, "#6E6E76", True, Qt.AlignCenter)
        p.setPen(QPen(QColor(255, 255, 255, 28), 1)); p.drawLine(QPointF(gx, gy + ch + 3), QPointF(gx + 7 * cw, gy + ch + 3))
        first_wd, ndays = _cal.monthrange(d.year, d.month)                      # Monday = 0
        offset = (first_wd + 1) % 7                                              # grid starts on Sunday
        today = dt.date.today()
        for n in range(1, ndays + 1):
            idx = offset + n - 1
            row, colm = divmod(idx, 7)
            cell = QRectF(gx + colm * cw, gy + ch + 8 + row * 26, cw, 26)
            weekend = colm in (0, 6)
            if n == d.day or (today.year, today.month, today.day) == (d.year, d.month, n) and n == d.day:
                p.setBrush(acc); p.setPen(Qt.NoPen); p.drawEllipse(cell.center(), 12.5, 12.5)
                self.text(p, cell, str(n), 10.5, "#FFFFFF", True, Qt.AlignCenter)
            else:
                self.text(p, cell, str(n), 10.5, "#6E6E76" if weekend else "#F2F2F4", True, Qt.AlignCenter)
            if dt.date(d.year, d.month, n).isoformat() in self.marks and n != d.day:
                p.setBrush(acc); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(cell.center().x(), cell.bottom() - 2.5), 2.2, 2.2)
        if self.items:
            strip = QRectF(14, 202, self.width() - 28, 28)
            _tile(p, strip, self.pal, 14)
            self.icon(p, "bell", acc.name(), strip.x() + 10, strip.y() + 6, 16)
            it = self.items[0]
            more = f"   +{len(self.items) - 1} more" if len(self.items) > 1 else ""
            self.text(p, QRectF(strip.x() + 34, strip.y(), strip.width() - 44, strip.height()),
                      f"{it['text']}  ·  {it.get('sub', '')}{more}", 9.5, "#E6E6EA")


# ================================================================================================== system
class SystemPanel(Panel):
    """CPU / RAM / GPU / network / disk as live tiles."""

    def __init__(self, card=None, pal=None, bare=True, parent=None):
        super().__init__(pal or theme.C, bare, (484, 232), parent)
        c = card or {}
        self.d = {"cpu": c.get("cpu", 0), "ram": c.get("ram", 0), "ram_used": c.get("ram_used", 0), "ram_total": c.get("ram_total", 0),
                  "disk": c.get("disk", 0), "gpu": c.get("gpu"), "up": c.get("up", 0), "down": c.get("down", 0)}
        self._net = None
        self._timer = QTimer(self); self._timer.timeout.connect(self._sample); self._timer.start(1000)
        QTimer.singleShot(60, self._sample)

    def _sample(self):
        if not self.isVisible():
            return
        try:
            import psutil
            from Backend import SystemControl as SC
            vm = psutil.virtual_memory()
            now, io = time.time(), psutil.net_io_counters()
            if self._net:
                dtm = max(0.2, now - self._net[0])
                self.d["up"] = (io.bytes_sent - self._net[1].bytes_sent) * 8 / dtm / 1e6
                self.d["down"] = (io.bytes_recv - self._net[1].bytes_recv) * 8 / dtm / 1e6
            self._net = (now, io)
            self.d.update(cpu=psutil.cpu_percent(), ram=vm.percent, ram_used=vm.used / 2 ** 30, ram_total=vm.total / 2 ** 30,
                          disk=psutil.disk_usage("/").percent if not hasattr(psutil, "WINDOWS") or not psutil.WINDOWS else psutil.disk_usage("C:\\").percent,
                          gpu=SC.gpu_percent_cached())
        except Exception:
            pass
        self.update()

    def paint_content(self, rect):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        acc = self.accent
        self.text(p, QRectF(20, 10, 300, 26), "Hardware Monitor", 12, "#F5F5F7", True)
        d = self.d
        gpu = d["gpu"]
        rows = [
            (("cpu", "CPU", f"{d['cpu']:.0f}%", d["cpu"] / 100, acc.name()), ("arrow-up", "NET UP", f"{d['up']:.1f} Mbps", None, acc.name())),
            (("layers", "RAM", f"{d['ram_used']:.1f} / {d['ram_total']:.1f} GB", d["ram"] / 100, WARM), ("arrow-down", "NET DOWN", f"{d['down']:.1f} Mbps", None, acc.name())),
            (("monitor", "GPU", f"{gpu:.0f}%" if gpu is not None else "n/a", (gpu or 0) / 100, RED), ("database", "DISK", f"{d['disk']:.0f}%", d["disk"] / 100, acc.name())),
        ]
        tw, th = 224, 56
        for r, pair in enumerate(rows):
            for c, (ic, label, val, frac, color) in enumerate(pair):
                x, y = 12 + c * (tw + 12), 42 + r * (th + 8)
                _tile(p, QRectF(x, y, tw, th), self.pal, 14)
                self.icon(p, ic, color, x + 12, y + 18, 20)
                self.text(p, QRectF(x + 44, y + 5, tw - 52, 16), label, 8.5, "#8E8E96", False)
                self.text(p, QRectF(x + 44, y + 19, tw - 52, 22), val, 12.5, "#F5F5F7", True)
                if frac is not None:
                    tr = QRectF(x + 44, y + th - 11, tw - 60, 3.5)
                    p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 34)); p.drawRoundedRect(tr, 1.75, 1.75)
                    p.setBrush(QColor(color)); p.drawRoundedRect(QRectF(tr.x(), tr.y(), tr.width() * max(0.02, min(1.0, frac)), tr.height()), 1.75, 1.75)


# ================================================================================================== weather
def _sky(desc: str) -> str:
    d = (desc or "").lower()
    if any(k in d for k in ("thunder", "storm")):
        return "storm"
    if any(k in d for k in ("snow", "sleet", "blizzard", "ice")):
        return "snow"
    if any(k in d for k in ("rain", "drizzle", "shower")):
        return "rain"
    if any(k in d for k in ("fog", "mist", "haze", "smoke")):
        return "fog"
    if "partly" in d or "patchy" in d:
        return "partly"
    if any(k in d for k in ("cloud", "overcast")):
        return "cloud"
    return "clear"


class WeatherPanel(Panel):
    def __init__(self, card=None, pal=None, bare=True, parent=None):
        super().__init__(pal or theme.C, bare, (508, 200), parent)
        self.c = card or {}

    def _cloud(self, p, cx, cy, s, color):
        p.setPen(Qt.NoPen); p.setBrush(color)
        for x, y, r in ((-0.30, 0.08, 0.24), (0.02, -0.08, 0.32), (0.34, 0.10, 0.22)):          # (opaque, so overlapping shapes merge cleanly)
            p.drawEllipse(QPointF(cx + s * x, cy + s * y), s * r, s * r)
        p.drawRoundedRect(QRectF(cx - s * 0.54, cy + s * 0.08, s * 1.10, s * 0.26), s * 0.13, s * 0.13)

    def paint_content(self, rect):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        acc = self.accent
        c = self.c
        city = c.get("city") or "Weather"
        temp, desc = c.get("temp"), c.get("desc") or ""
        self.text(p, QRectF(26, 16, 250, 22), str(city), 10.5, "#9A9AA2", True)
        kind = _sky(desc)
        ix, iy = 78, 92
        sun, cloud = acc.lighter(125), acc.lighter(112)
        if kind in ("clear", "partly"):
            sx, sy = (ix - 18, iy - 14) if kind == "partly" else (ix + 4, iy + 2)
            p.setBrush(sun); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(sx, sy), 15, 15)
            p.setPen(QPen(sun, 3, Qt.SolidLine, Qt.RoundCap))
            for k in range(8):
                a = k * math.pi / 4
                p.drawLine(QPointF(sx + math.cos(a) * 22, sy + math.sin(a) * 22), QPointF(sx + math.cos(a) * 28, sy + math.sin(a) * 28))
        if kind != "clear":
            self._cloud(p, ix + 12, iy + 8, 74, cloud)
        if kind in ("rain", "storm", "snow"):
            p.setPen(QPen(sun if kind != "snow" else QColor("#FFFFFF"), 3, Qt.SolidLine, Qt.RoundCap))
            for k in range(3):
                x = ix - 6 + k * 18
                p.drawLine(QPointF(x, iy + 40), QPointF(x - 4 if kind != "snow" else x, iy + 52))
        t = f"{temp}°" if temp is not None else "--"
        p.setPen(QColor("#FFFFFF")); f = theme.font(46, True); f.setWeight(QFont.Bold); p.setFont(f)
        p.drawText(QRectF(142, 52, 150, 76), Qt.AlignLeft | Qt.AlignVCenter, t)
        self.text(p, QRectF(26, 148, 262, 30), desc.capitalize() if desc else "", 13, "#F2F2F4", True)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1)); p.drawLine(QPointF(300, 22), QPointF(300, 178))
        tiles = [("wind", "Wind", f"{c.get('wind', '--')} km/h"), ("thermometer", "Feels Like", f"{c.get('feels', '--')}°"), ("droplet", "Humidity", f"{c.get('humidity', '--')}%")]
        for i, (ic, label, val) in enumerate(tiles):
            r = QRectF(316, 14 + i * 58, 178, 52)
            _tile(p, r, self.pal, 14)
            self.icon(p, ic, acc.name(), r.x() + 12, r.y() + 14, 18)
            self.text(p, QRectF(r.x() + 40, r.y() + 5, 130, 18), label, 9, "#8E8E96")
            self.text(p, QRectF(r.x() + 40, r.y() + 22, 130, 24), val, 12.5, "#F5F5F7", True)


# ================================================================================================== factory
TYPES = {"music": MusicPanel, "calendar": CalendarPanel, "system": SystemPanel, "weather": WeatherPanel}


def build(card, pal=None, bare=True):
    """A widget panel for card types music / calendar / system / weather, else None."""
    cls = TYPES.get((card or {}).get("type"))
    if cls is None:
        return None
    return cls(card, pal or theme.C, bare)
