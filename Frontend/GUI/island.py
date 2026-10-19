# -*- coding: utf-8 -*-
"""Dynamic Island - an always-on-top island at the top-centre of the active display.

Idle      a tiny floating pill ("Pill") or a bowl attached to the top edge ("Notch"), with a lit dot - or, while music plays,
          a live beat wave that follows the real output loudness (as in the design). Hover it while music plays: the player opens.
Tap       the pill folds out into a chat: a one-line input bar; send a message and the latest messages appear above it, the island
          grows with every new message up to a fixed maximum height (then it scrolls), with a voice on/off switch, "open the full
          chat" and a close button. It folds back after a few seconds of inactivity (never while you are typing, hovering or
          Jarvis is working / speaking) and can be reopened any time.
Voice     listening / thinking / speaking show an island bar with your orb + ribbon - or, in "Orb" mode, just the orb you chose on the
          Home page with no background at all.
Answers   rich results (weather, system, reminders, music ...) appear as the designed widgets; pictures show the dot-matrix animation
          and dissolve into the finished image.
Beyond a notification pill: it is sized by its content (no clipping), follows the display you choose, stays above full-screen apps
and queues nothing behind your back - a new request simply replaces the old card, while the chat keeps its history.
"""
import sys
import time

from PyQt5.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, pyqtProperty, pyqtSignal
from PyQt5.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen, QRegion
from PyQt5.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget)

from Backend import Config, LLM
from . import cards, icons, islandwidgets, theme
from .glass import GlassOrb
from .islandchat import ChatPanel
from .theme import col
from .widgets import IconButton

WIN_W, WIN_H = 680, 560
TOP_PILL = 10                 # gap above the floating pill (the notch shape sits flush at 0)
GLOW = 12                     # glow / hit margin around the island
IDLE_W, IDLE_H = 76, 22       # design: a very small pill
WAVE_W, WAVE_H = 104, 24
CHAT_W = 580
MAX_SCALE, MIN_SCALE = 1.40, 0.70
ORB_MIN, ORB_MAX = 56, 150    # the fixed limits for the orb-only look
CHAT_STALE_S = 300            # reopening within this time shows the conversation again; later it starts fresh
WIDGET_CARDS = ("music", "calendar", "system", "weather")
HIST_SKIP = ("browse", "notify", "level")


def _lerp(a, b, t):
    return a + (b - a) * t


class DynamicIsland(QWidget):
    openChatRequested = pyqtSignal()
    openMainRequested = pyqtSignal()
    submitText = pyqtSignal(str)
    micRequested = pyqtSignal()
    stopRequested = pyqtSignal()
    snoozeRequested = pyqtSignal(str, int)

    def __init__(self, engine):
        super().__init__(None)
        self.engine = engine
        self.setWindowTitle("Jarvis Island")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(WIN_W, WIN_H)
        self.setMouseTracking(True)
        self.mode = "hidden"
        self.accent_key = "accent"
        self.enabled = True
        self._pill = QRectF((WIN_W - IDLE_W) / 2, TOP_PILL, IDLE_W, IDLE_H)
        self._hover = False
        self._content = None
        self._speaking = False
        self._wave = None
        self._glass = []                                  # live orbs in the current content (they receive the mic level)
        self._bare = False                                # Orb look: no island background at all
        self._chat = None
        self._hist = []                                   # conversation of this session: (role, text, ts, card)
        self._hist_t = 0.0
        self._last_activity = time.time()
        self._think_text = ""
        self._think_label = None
        self._gen_jobs = set()
        self._track = None
        self._beat = islandwidgets.BeatModel(38)
        self._beat_t = time.perf_counter()
        self._edit = None
        self._gen_hold = False                            # a picture is still being made: keep its card up
        self._result_job = None
        self._base_secs = 4.0
        self._shape, self._idle_style, self._listen_style, self._scale = "Pill", "Auto", "Bar", 1.0

        self._morph = QPropertyAnimation(self, b"pill", self)
        self._morph.setDuration(420)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(200)
        self._fade.finished.connect(self._after_fade)
        self._dismiss = QTimer(self); self._dismiss.setSingleShot(True); self._dismiss.timeout.connect(self.collapse)
        self._click_timer = QTimer(self); self._click_timer.setSingleShot(True); self._click_timer.timeout.connect(self._single_click)
        self._hover_timer = QTimer(self); self._hover_timer.setSingleShot(True); self._hover_timer.timeout.connect(self._hover_open)
        self._chat_poll = QTimer(self); self._chat_poll.setInterval(400); self._chat_poll.timeout.connect(self._chat_tick)
        self._beat_timer = QTimer(self); self._beat_timer.setInterval(33); self._beat_timer.timeout.connect(self._beat_tick)
        self._top_timer = QTimer(self); self._top_timer.setInterval(2000); self._top_timer.timeout.connect(self._keep_on_top)
        self._top_timer.start()
        self.reload_settings()

        e = engine
        e.stateChanged.connect(self._on_state)
        e.levelChanged.connect(self._on_level)
        e.assistantSaid.connect(self._on_result)
        e.userSaid.connect(self._on_user)
        e.thinkingText.connect(self._on_thinking_text)
        e.event.connect(self._on_event)
        e.nowPlaying.connect(self._on_track)
        e.mutedChanged.connect(lambda _m: self._sync_voice())
        e.imageEvent.connect(self._on_image_event)
        self._track = getattr(e, "track", None)

    # ------------------------------------------------------------------ the animated rectangle
    def _get_pill(self):
        return self._pill

    def _set_pill(self, r):
        self._pill = r
        m = r.adjusted(-GLOW - 20, -GLOW, GLOW + 20, GLOW).toAlignedRect()
        self.setMask(QRegion(m.intersected(self.rect())))
        self.update()

    pill = pyqtProperty(QRectF, _get_pill, _set_pill)

    # ------------------------------------------------------------------ settings
    def reload_settings(self):
        self.enabled = Config.flag("IslandEnabled", True)
        self.idle_pill = Config.flag("IslandMini", True)
        self._shape = "Notch" if Config.get("IslandShape", "Pill").lower() == "notch" else "Pill"
        self._idle_style = Config.get("IslandIdle", "Auto").capitalize()
        self._listen_style = "Orb" if Config.get("IslandListenStyle", "Bar").lower() == "orb" else "Bar"
        try:
            self._scale = max(MIN_SCALE, min(MAX_SCALE, int(Config.get("IslandSize", "100")) / 100.0))
        except ValueError:
            self._scale = 1.0
        if not self.enabled:
            self._hide_now()
        elif self.mode == "idle":
            self.show_idle()
        elif self.idle_pill and self.mode == "hidden":
            self.show_idle()
        self.update()

    def _top(self):
        return 0 if self._shape == "Notch" else TOP_PILL

    def _screen(self):
        pref = Config.get("IslandDisplay", "cursor").lower()
        screens = sorted(QGuiApplication.screens(), key=lambda s: (s.geometry().x(), s.geometry().y()))
        if pref == "primary":
            return QGuiApplication.primaryScreen()
        if pref.isdigit() and 1 <= int(pref) <= len(screens):
            return screens[int(pref) - 1]
        return QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()

    def _place(self):
        g = self._screen().geometry()
        self.move(g.center().x() - WIN_W // 2, g.top())

    def _pal(self):
        return theme.island_pal()

    def _accent(self):
        c = Config.get("IslandAccent", "").strip()
        if c:
            q = QColor(c if c.startswith("#") else "#" + c)
            if q.isValid():
                return q
        return col(self.accent_key, pal=self._pal())

    def _keep_on_top(self):
        """Stay above full-screen apps and the taskbar: re-assert 'topmost' without taking focus."""
        if sys.platform != "win32" or not self.isVisible() or not Config.flag("IslandOverFullscreen", True):
            return
        try:
            import ctypes
            ctypes.windll.user32.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0040)
        except Exception:
            pass

    # ------------------------------------------------------------------ shapes
    def _idle_size(self):
        s = self._scale
        if self._gen_jobs:
            return round(138 * s), round(IDLE_H * s)
        if self._wave_on():
            return round(WAVE_W * s), round(WAVE_H * s)
        return round(IDLE_W * s), round(IDLE_H * s)

    def _playing(self):
        return bool(self._track and getattr(self._track, "playing", False))

    def _wave_on(self):
        """Dot: never. Wave: always (flat when silent). Auto: only while music plays."""
        st = self._idle_style
        if st == "Dot":
            return False
        if st == "Wave":
            return True
        return self._playing()

    @staticmethod
    def _cubics_rect(x0, x1, y1, S, rb):
        """Notch body as 7 cubic segments (start point first): concave shoulders, straight sides, round bottom corners."""
        P0 = (x0 - S, 0.0)
        t3 = lambda a, b: (a + (b - a) / 3.0, a + 2 * (b - a) / 3.0)                           # noqa: E731
        ys = t3(S, y1 - rb)
        xs = t3(x0 + rb, x1 - rb)
        yr = t3(y1 - rb, S)
        return P0, [((x0 - S / 3.0, 0.0), (x0, S / 3.0), (x0, S)),
                    ((x0, ys[0]), (x0, ys[1]), (x0, y1 - rb)),
                    ((x0, y1 - rb / 3.0), (x0 + rb / 3.0, y1), (x0 + rb, y1)),
                    ((xs[0], y1), (xs[1], y1), (x1 - rb, y1)),
                    ((x1 - rb / 3.0, y1), (x1, y1 - rb / 3.0), (x1, y1 - rb)),
                    ((x1, yr[0]), (x1, yr[1]), (x1, S)),
                    ((x1, S / 3.0), (x1 + S / 3.0, 0.0), (x1 + S, 0.0))]

    @staticmethod
    def _cubics_bowl(cx, wt, wb, h):
        """The idle notch of the design: wide at the top edge, flowing down into a small round bottom."""
        x0, x1 = cx - wb / 2.0, cx + wb / 2.0
        P0 = (cx - wt / 2.0, 0.0)
        return P0, [(((cx - wt / 2.0) + wt * 0.16, 0.0), (x0 - 3, h * 0.20), (x0, h * 0.55)),
                    ((x0, h * 0.62), (x0 + 0.4, h * 0.70), (x0 + 0.8, h * 0.78)),
                    ((x0 + 2, h * 0.92), (x0 + wb * 0.12, h), (cx - wb * 0.18, h)),
                    ((cx - wb * 0.06, h), (cx + wb * 0.06, h), (cx + wb * 0.18, h)),
                    ((x1 - wb * 0.12, h), (x1 - 2, h * 0.92), (x1 - 0.8, h * 0.78)),
                    ((x1 - 0.4, h * 0.70), (x1, h * 0.62), (x1, h * 0.55)),
                    ((x1 + 3, h * 0.20), ((cx + wt / 2.0) - wt * 0.16, 0.0), (cx + wt / 2.0, 0.0))]

    def _shape_path(self, r: QRectF) -> QPainterPath:
        return island_shape_path(r, self._shape, self._idle_size()[1])

    # ------------------------------------------------------------------ painting
    def paintEvent(self, _):
        if self._bare:                                     # Orb look: the orb draws itself, nothing else
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self._pill
        pal = self._pal()
        c = self._accent()
        light = QColor(pal["bg"]).lightness() > 128
        path = self._shape_path(r)
        rad = min(r.height() / 2, 30)
        if self._shape != "Notch":
            for i in range(GLOW, 0, -2):                   # soft outer glow
                a = int(6 * (1 - i / GLOW) ** 1.8) + 1
                p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), a), 2)); p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(r.adjusted(-i, -i, i, i), rad + i, rad + i)
        if light:
            for i in range(5, 0, -1):
                p.setPen(Qt.NoPen); p.setBrush(QColor(20, 30, 60, 5 * (6 - i)))
                p.drawRoundedRect(r.adjusted(-i, -i + 2, i, i + 3), rad + i, rad + i)
        p.setPen(Qt.NoPen); p.setBrush(QColor(pal["bg"]))
        p.drawPath(path)
        p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), (110 if light else 85) if self.mode != "idle" else 60), 1.0)); p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        if self.mode == "idle":
            self._paint_idle(p, r, path, c)

    def _paint_idle(self, p, r, path, c):
        notch = self._shape == "Notch"
        if self._wave_on() and not self._gen_jobs:
            p.save(); p.setClipPath(path)
            n = self._beat.n
            gap = (r.width() * (0.62 if notch else 0.88)) / n
            x0 = r.center().x() - gap * n / 2
            bw = max(1.2, gap * 0.44)
            p.setPen(QPen(c, bw, Qt.SolidLine, Qt.RoundCap))
            maxh = r.height() * (0.72 if notch else 0.95)
            for i, v in enumerate(self._beat.v):
                x = x0 + gap * (i + 0.5)
                hh = max(1.0, v * maxh)
                if notch:                                  # hangs from the top edge
                    p.drawLine(QPoint(int(x), int(r.top() + 1)), QPoint(int(x), int(r.top() + 1 + hh)))
                else:                                      # stands on the bottom edge
                    p.drawLine(QPoint(int(x), int(r.bottom() - 1)), QPoint(int(x), int(r.bottom() - 1 - hh)))
            p.restore()
        elif not self._gen_jobs:
            p.setPen(Qt.NoPen)
            cy = r.center().y() + (r.height() * 0.08 if notch else 0)
            k = self._scale
            p.setBrush(QColor(c.red(), c.green(), c.blue(), 46))
            p.drawEllipse(QRectF(r.center().x() - 5.6 * k, cy - 5.6 * k, 11.2 * k, 11.2 * k))
            p.setBrush(c)
            p.drawEllipse(QRectF(r.center().x() - 3.4 * k, cy - 3.4 * k, 6.8 * k, 6.8 * k))

    def _beat_tick(self):
        if not self._beat_wanted():
            self._sync_beat()
            return
        now = time.perf_counter()
        self._beat.step(min(0.08, now - self._beat_t), self._playing())
        self._beat_t = now
        self.update()

    def _beat_wanted(self):
        """The idle wave animates while music plays (and until the bars have settled afterwards)."""
        return (self.mode == "idle" and self._wave_on() and self.isVisible() and not self._gen_jobs
                and (self._playing() or max(self._beat.v) > 0.02))

    def _sync_beat(self):
        """Run the loudness meter and the 30 fps timer only while the idle island is actually dancing."""
        from Backend import NowPlaying
        want = self._beat_wanted()
        if want and not self._beat_timer.isActive():
            if not getattr(self, "_meter_on", False):
                NowPlaying.meter.acquire()
                self._meter_on = True
            self._beat_t = time.perf_counter()
            self._beat_timer.start()
        elif not want and self._beat_timer.isActive():
            self._beat_timer.stop()
            if getattr(self, "_meter_on", False):
                NowPlaying.meter.release()
                self._meter_on = False
            self.update()

    # ------------------------------------------------------------------ show / hide machinery
    def _target_rect(self, w, h):
        return QRectF((WIN_W - w) / 2, self._top(), w, h)

    def _morph_to(self, w, h, then=None, duration=420, overshoot=True):
        self._morph.stop()
        self._morph.setDuration(duration)
        curve = QEasingCurve(QEasingCurve.OutBack if overshoot else QEasingCurve.OutCubic)
        if overshoot:
            curve.setOvershoot(0.9)
        self._morph.setEasingCurve(curve)
        self._morph.setStartValue(self._pill)
        self._morph.setEndValue(self._target_rect(w, h))
        try:
            self._morph.finished.disconnect()
        except TypeError:
            pass
        if then:
            def once():
                try:
                    self._morph.finished.disconnect(once)
                except TypeError:
                    pass
                then()
            self._morph.finished.connect(once)
        self._morph.start()

    def _ensure_visible(self):
        if not self.isVisible():
            self._place()
            iw, ih = self._idle_size()
            self._pill = self._target_rect(iw, ih)
            self._set_pill(self._pill)
            self.setWindowOpacity(0.0)
            self.show()
            self._fade.stop(); self._fade.setStartValue(0.0); self._fade.setEndValue(1.0); self._fade.start()
        elif self._fade.endValue() == 0.0 and self._fade.state() == QPropertyAnimation.Running:
            self._fade.stop(); self._fade.setStartValue(self.windowOpacity()); self._fade.setEndValue(1.0); self._fade.start()
        self.raise_()

    def _clear_gen_pill(self):
        for name in ("_gen_dots", "_gen_label"):
            w = getattr(self, name, None)
            if w is not None:
                try:
                    w.hide(); w.deleteLater()
                except RuntimeError:
                    pass
                setattr(self, name, None)

    def _clear_content(self):
        self._clear_gen_pill()
        if self._content is not None:
            self._content.hide(); self._content.deleteLater(); self._content = None
        self._wave = None
        self._glass = []
        self._chat = None
        self._edit = None
        self._think_label = None
        self._bare = False
        self._chat_poll.stop()

    def _stop_timers(self):
        self._dismiss.stop()
        self._hover_timer.stop()

    def _reveal(self, content):
        if self._content is content:
            fx = QGraphicsOpacityEffect(content); content.setGraphicsEffect(fx)
            content.show()
            a = QPropertyAnimation(fx, b"opacity", content); a.setDuration(180); a.setStartValue(0); a.setEndValue(1)
            a.finished.connect(lambda: content.setGraphicsEffect(None)); a.start(); content._a = a

    def _present(self, mode, accent, builder, w, h_fn, duration=420):
        """Common pipeline: fade old content -> morph the island -> fade in the new content."""
        if not self.enabled:
            return
        self.mode, self.accent_key = mode, accent
        self._stop_timers()
        self._ensure_visible()
        self._clear_content()
        content = QWidget(self)
        content.setAttribute(Qt.WA_TranslucentBackground)
        content.setStyleSheet("background: transparent;")
        content.setFixedWidth(w - 36)
        lay = builder(content)
        lay.activate()
        h = h_fn(content, lay)
        content.setFixedHeight(h - 8)
        content.move(int((WIN_W - w) / 2 + 18), self._top() + 4)
        content.hide()
        self._content = content
        self._sync_beat()
        self.update()
        self._morph_to(w, h, lambda: self._reveal(content), duration)

    def _present_widget(self, mode, accent, widget, w, h, duration=420, then=None):
        """Same, but the content is an already built widget (chat panel, widget panels)."""
        if not self.enabled:
            return
        self.mode, self.accent_key = mode, accent
        self._stop_timers()
        self._ensure_visible()
        self._clear_content()
        widget.setParent(self)
        widget.setFixedWidth(w - 36)
        widget.setFixedHeight(h - 8)
        widget.move(int((WIN_W - w) / 2 + 18), self._top() + 4)
        widget.hide()
        self._content = widget
        self._sync_beat()
        self.update()

        def done():
            self._reveal(widget)
            if then:
                then()
        self._morph_to(w, h, done, duration)

    def show_idle(self):
        if not self.enabled:
            return
        self.mode, self.accent_key = "idle", "accent"
        self._stop_timers()
        self._clear_content()
        self._ensure_visible()
        iw, ih = self._idle_size()
        self._morph_to(iw, ih, duration=300, overshoot=False)
        self._layout_gen_pill()
        QTimer.singleShot(0, self._sync_beat)

    def collapse(self):
        self._stop_timers()
        self._chat_poll.stop()
        if self.mode in ("hidden", "idle"):
            return
        if self.idle_pill and self.enabled:
            self.show_idle()
            return
        self.mode = "hidden"
        self._clear_content()
        iw, ih = self._idle_size()
        self._morph_to(iw, ih, duration=260)
        self._fade.stop(); self._fade.setStartValue(self.windowOpacity()); self._fade.setEndValue(0.0)
        QTimer.singleShot(120, self._fade.start)
        self._sync_beat()

    def _after_fade(self):
        if self.windowOpacity() <= 0.01 and self.mode == "hidden":
            self.hide()
            self._sync_beat()

    def _hide_now(self):
        self._stop_timers(); self.mode = "hidden"; self._clear_content(); self.hide(); self._sync_beat()

    # ------------------------------------------------------------------ small builders
    def _orb(self, state, size=46):
        o = GlassOrb(pal=self._pal(), interactive=False)
        o.setMinimumSize(0, 0); o.setFixedSize(size, size); o.set_state(state)
        self._glass.append(o)
        return o

    def _ribbon(self, state, w=110, h=34):
        r = GlassOrb(ribbon=True, pal=self._pal(), interactive=False)
        r.setFixedSize(w, h); r.set_state(state)
        self._glass.append(r)
        return r

    def _row(self, content, spacing=12):
        lay = QHBoxLayout(content); lay.setContentsMargins(8, 4, 8, 4); lay.setSpacing(spacing)
        return lay

    def _glyph(self, name, key, size=22, ring=True):
        l = QLabel(); l.setFixedSize(34, 34); l.setAlignment(Qt.AlignCenter)
        c = self._pal()[key]
        qc = QColor(c)
        l.setStyleSheet(f"background: rgba({qc.red()},{qc.green()},{qc.blue()},38); border-radius: 17px;" if ring else "background:transparent;")
        l.setPixmap(icons.pixmap(name, c, size))
        return l

    # ------------------------------------------------------------------ voice presence: Bar or Orb
    def _orb_dims(self):
        try:
            s = max(ORB_MIN, min(ORB_MAX, int(Config.get("IslandOrbSize", "96"))))
        except ValueError:
            s = 96
        glass = Config.get("OrbStyle", "Glass").lower() == "glass"
        return (int(s * 1.8), s) if glass else (s, s)

    def _present_orb(self, state, text=""):
        """Orb look: the Home orb you picked, floating on its own - no bar, no background."""
        from .orbs import make_orb
        if not self.enabled:
            return
        ow, oh = self._orb_dims()
        label_h = 26 if text else 0
        w, h = max(ow + 28, 300 if state == "thinking" else 0), oh + label_h + 12        # thinking: room for the live status text
        self.mode, self.accent_key = state, "accent2" if state == "thinking" else "accent"
        self._stop_timers()
        self._ensure_visible()
        self._clear_content()
        self._bare = True
        content = QWidget(self)
        content.setAttribute(Qt.WA_TranslucentBackground)
        content.setStyleSheet("background: transparent;")
        content.setFixedSize(w, h)
        v = QVBoxLayout(content); v.setContentsMargins(0, 6, 0, 6); v.setSpacing(2)
        orb = make_orb(transparent=True, interactive=False, pal=self._pal())
        orb.setMinimumSize(0, 0); orb.setFixedSize(ow, oh); orb.set_state(state)
        self._glass.append(orb)
        v.addWidget(orb, 0, Qt.AlignHCenter)
        if state == "thinking":
            lab = QLabel(text if len(text) < 40 else text[:38] + "…")
            lab.setFont(theme.font(9.5)); lab.setAlignment(Qt.AlignCenter)
            pal = self._pal()
            lab.setStyleSheet(f"color:{pal['text']}; background: rgba(0,0,0,150); border-radius: 11px; padding: 3px 12px;")
            v.addWidget(lab, 0, Qt.AlignHCenter)
            self._think_label = lab
        content.move(int((WIN_W - w) / 2), self._top() + 2)
        self._content = content
        self._pill = QRectF((WIN_W - w) / 2, self._top() + 2, w, h)
        self._set_pill(self._pill)
        content.show()
        self.update()

    def show_listening(self):
        if self._listen_style == "Orb":
            self._present_orb("listening")
            return

        def build(c):
            lay = self._row(c)
            lay.addWidget(self._orb("listening"))
            t = QLabel("Listening…"); t.setFont(theme.font(11.5, True)); t.setStyleSheet(f"color:{self._pal()['text']};")
            lay.addWidget(t, 1)
            lay.addWidget(self._ribbon("listening"))
            return lay
        self._present("listening", "accent", build, 360, lambda c, l: 60)

    def show_thinking(self, text="Thinking…"):
        if self._listen_style == "Orb":
            self._present_orb("thinking", text)
            return

        def build(c):
            lay = self._row(c)
            lay.addWidget(self._orb("thinking"))
            t = QLabel(text if len(text) < 38 else text[:36] + "…"); t.setFont(theme.font(11, False)); t.setStyleSheet(f"color:{self._pal()['muted']};")
            self._think_label = t
            lay.addWidget(t, 1)
            lay.addWidget(self._ribbon("thinking", 84, 30))
            return lay
        self._present("thinking", "accent2", build, 380, lambda c, l: 60, duration=360)

    # ------------------------------------------------------------------ the chat
    def _hist_add(self, role, text, card=None):
        import datetime as dt
        if card and card.get("type") in HIST_SKIP:
            card = None
        self._hist.append((role, text, dt.datetime.now().isoformat(timespec="seconds"), card))
        self._hist = self._hist[-60:]
        self._hist_t = time.time()

    def show_chat(self, focus=True):
        """Tap on the pill / hotkey: a one-line input; the panel grows as the conversation does."""
        if not self.enabled:
            return
        pal = self._pal()
        hist = self._hist[-14:] if (self._hist and time.time() - self._hist_t < CHAT_STALE_S) else []
        panel = ChatPanel(pal, CHAT_W - 36, history=hist)
        panel.submitted.connect(self._chat_submit)
        panel.micClicked.connect(self.micRequested.emit)
        panel.openAppClicked.connect(lambda: (self.openChatRequested.emit(), self.collapse()))
        panel.closeClicked.connect(self.collapse)
        panel.voiceToggled.connect(self._voice_toggled)
        panel.activity.connect(self._chat_activity)
        panel.sizeChanged.connect(self._chat_resized)
        self._last_activity = time.time()
        h = panel.desired_height() + 8
        self._present_widget("chat", "accent", panel, CHAT_W, h, duration=360, then=lambda: (self._focus_input() if focus else None))
        self._chat = panel                                    # (set after presenting: presenting clears the previous content first)
        self._edit = panel.edit
        self._sync_voice()
        self._chat_poll.start()
        if self.engine.state in ("thinking",):
            panel.set_busy(True, self._think_text or "Thinking…")

    def _chat_resized(self):
        if self.mode != "chat" or self._chat is None:
            return
        h = self._chat.desired_height() + 8
        self._chat.setFixedHeight(h - 8)
        self._morph_to(CHAT_W, h, duration=240, overshoot=False)

    def _chat_submit(self, text):
        self._hist_add("user", text)
        if self._chat:
            self._chat.add_message("user", text)
            self._chat.set_busy(True, "Thinking…")
        self._last_activity = time.time()
        self.submitText.emit(text)

    def _chat_activity(self):
        self._last_activity = time.time()

    def _chat_tick(self):
        """Fold back after N seconds of inactivity - but never while you type, hover, or Jarvis is busy / speaking."""
        if self.mode != "chat" or self._chat is None:
            self._chat_poll.stop()
            return
        try:
            secs = float(Config.get("IslandChatCollapse", "4"))
        except ValueError:
            secs = 4.0
        if secs <= 0:
            return
        busy = self.engine.state in ("thinking", "speaking", "listening") or self._chat._busy
        if (not self._chat.text_empty()) or self._chat.hovered() or busy or self.underMouse():
            self._last_activity = time.time()
            return
        if time.time() - self._last_activity >= secs:
            self.collapse()

    def _focus_input(self):
        if self.mode == "chat" and self._edit is not None:
            try:
                from Backend import WindowControl as WC
                if WC.IS_WIN:
                    WC.focus(int(self.winId()))
            except Exception:
                pass
            self.activateWindow()
            self._edit.setFocus()

    def _voice_toggled(self, allow):
        self.engine.set_island_voice(bool(allow))
        self._sync_voice()

    def _sync_voice(self):
        if self._chat is not None:
            try:
                self._chat.set_voice(Config.flag("IslandSpeak", False), self.engine.muted)
            except RuntimeError:
                pass

    # ------------------------------------------------------------------ results
    def show_result(self, result):
        card = result.card
        prov = result.extra.get("provider")
        ctype = (card or {}).get("type")
        compact_types = ("level", "timer", "window", "info", "notify", "shot")
        compact = bool(card) and ctype in compact_types and result.ok
        key = "err" if not result.ok else ("warn" if result.kind == "blocked" else "accent")
        gen_running = ctype in ("generating",) and not self._job_done(card)
        self._gen_hold = gen_running
        self._result_job = card.get("job") if ctype == "generating" else None

        def build(c):
            v = QVBoxLayout(c); v.setContentsMargins(8, 6, 8, 6); v.setSpacing(8)
            top = QHBoxLayout(); top.setSpacing(10)
            top.addWidget(self._glyph(result.icon if icons.exists(result.icon) else "cpu", key, 20))
            name = QLabel(Config.assistant_name() + (f"  ·  via {LLM.NAMES.get(prov, prov)}" if prov and result.kind == 'chat' else '')); name.setFont(theme.font(9, True)); name.setStyleSheet(f"color: {self._pal()[key]};")
            top.addWidget(name)
            self._wave = self._ribbon("speaking", 64, 22)
            self._wave.setVisible(self._speaking)
            top.addWidget(self._wave)
            top.addStretch(1)
            cp = IconButton("copy", "Copy\nCopy this answer.", 14, color=self._pal()["muted"], box=26)
            cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(result.text))
            top.addWidget(cp)
            op = IconButton("message-square", "Open in app\nSee this in the chat window.", 14, color=self._pal()["muted"], box=26); op.clicked.connect(self.openChatRequested.emit)
            top.addWidget(op)
            self._stop_btn = IconButton("volume-x", "Stop speaking\nSilence this answer.", 14, color=self._pal()["muted"], box=26); self._stop_btn.clicked.connect(self.stopRequested.emit)
            self._stop_btn.setVisible(self._speaking)
            top.addWidget(self._stop_btn)
            x = IconButton("x", "Dismiss\nClose this card.", 14, color=self._pal()["muted"], box=26); x.clicked.connect(self.collapse)
            top.addWidget(x)
            v.addLayout(top)
            cw = cards.build(card, pal=self._pal(), auto=True, bare=True) if card else None
            show_text = not compact and ctype not in ("items", "generating") and not (ctype == 'browse' and result.kind == 'action')
            if show_text or (ctype == "generating"):
                body = QLabel(result.text); body.setWordWrap(True); body.setFont(theme.font(11)); body.setStyleSheet(f"color:{self._pal()['text']};")
                body.setTextInteractionFlags(Qt.TextSelectableByMouse)
                v.addWidget(body)
            if cw is not None and hasattr(cw, 'interacting'):
                cw.interacting.connect(lambda on: self._dismiss.stop() if on else self._dismiss.start(2600))
            if cw is not None and hasattr(cw, 'finished'):
                if ctype == "generating":
                    cw.finished.connect(lambda *_: (setattr(self, "_gen_hold", False), self._dismiss.start(9000)))   # ready: leave it up a while
                else:
                    cw.finished.connect(lambda _m: self._dismiss.start(1800))        # browser card opened -> tidy away
            if cw:
                if ctype in WIDGET_CARDS:
                    v.addWidget(cw, 0, Qt.AlignHCenter)
                else:
                    holder = QFrame(); holder.setObjectName("cardholder"); holder.setStyleSheet(f"QFrame#cardholder{{background:{self._pal()['panel2']}; border-radius:12px;}}")
                    hl = QVBoxLayout(holder); hl.setContentsMargins(12, 10, 12, 10); hl.addWidget(cw, 0, Qt.AlignHCenter if ctype in ("generating", "images") else Qt.AlignLeft); v.addWidget(holder)
            return v

        def height(c, lay):
            return min(WIN_H - 30, lay.heightForWidth(c.width()) + 22) if lay.hasHeightForWidth() else min(WIN_H - 30, lay.sizeHint().height() + 22)

        w = 470 if not compact else (500 if ctype == 'shot' else 400)
        if ctype == 'browse':
            w = 500
        if ctype in WIDGET_CARDS:
            w = 560
        if ctype in ("generating", "images"):
            w = 420
        long_text = len(result.text)
        w = 520 if long_text > 160 and not compact and ctype not in WIDGET_CARDS else w
        self._present("result", key, build, w, height)
        is_level = ctype == "level"
        base = 6.0 if is_level else 3.8 if compact else max(5.0, min(24.0, 2.5 + long_text * 0.05))
        if ctype == 'browse':
            base = 14.0 if card.get('auto_secs') else 30.0
        if ctype in WIDGET_CARDS:
            base = 10.0
        spoken = result.speak and not getattr(self.engine, "muted", False) and result.kind != "info" and self.engine.speak_replies or result.speak
        self._base_secs = base
        if gen_running:
            self._dismiss.stop()                              # keep the animation up until the picture arrives
        else:
            self._dismiss.start(int((base + (long_text * 0.075 if spoken and not compact and ctype not in WIDGET_CARDS else 0)) * 1000))

    @staticmethod
    def _job_done(card):
        try:
            from Backend import ImageGeneration as IG
            j = IG.job(card.get("job"))
            return bool(j and j.status in ("done", "error"))
        except Exception:
            return False

    def show_widget(self, card, secs=10.0, hover=False):
        """A designed widget (music / calendar / system / weather) directly in the island."""
        panel = islandwidgets.build(card, self._pal(), bare=True)
        if panel is None:
            return
        wrap = QWidget()
        wrap.setAttribute(Qt.WA_TranslucentBackground)
        lay = QVBoxLayout(wrap); lay.setContentsMargins(0, 4, 0, 4)
        lay.addWidget(panel, 0, Qt.AlignHCenter)
        x = IconButton("x", "Dismiss\nClose this widget.", 13, color=self._pal()["muted"], box=24, parent=wrap)
        x.clicked.connect(self.collapse)
        w, h = panel.width() + 56, panel.height() + 32
        x.move(w - 36 - 28, 2)
        x.raise_()
        self._widget_hover = hover
        if card.get("type") == "music":
            panel.set_track(self.engine.track)
            panel.controlled.connect(lambda _a: self._dismiss.start(int(secs * 1000)))
            self._music_panel = panel
        self._present_widget("widget", "accent", wrap, w, h, duration=380)
        self._dismiss.start(int(secs * 1000))

    def show_notify(self, ev):
        is_timer = ev["type"] == "timer_done"
        title = f"{ev['label']} finished" if is_timer else "Reminder"
        sub = "Your countdown is complete." if is_timer else ev["text"]

        def build(c):
            v = QVBoxLayout(c); v.setContentsMargins(8, 6, 8, 6); v.setSpacing(10)
            card = {"type": "notify", "icon": "clock" if is_timer else "bell", "title": title, "subtitle": sub}
            v.addWidget(cards.build(card, pal=self._pal()))
            row = QHBoxLayout(); row.setSpacing(10)
            ok = QPushButton("Dismiss"); ok.setCursor(Qt.PointingHandCursor)
            ok.setStyleSheet(f"QPushButton{{background:{self._pal()['accent']}; color:white; border:none; border-radius:14px; padding:7px 18px; font-weight:600;}}")
            ok.clicked.connect(self.collapse)
            sn = QPushButton("Snooze 5 min"); sn.setCursor(Qt.PointingHandCursor)
            sn.setStyleSheet(f"QPushButton{{background:{self._pal()['panel2']}; color:{self._pal()['text']}; border:none; border-radius:14px; padding:7px 18px;}}"
                             f"QPushButton:hover{{background:{self._pal()['border']};}}")
            sn.clicked.connect(lambda: (self.snoozeRequested.emit(sub if not is_timer else title, 5), self.collapse()))
            row.addWidget(ok); row.addWidget(sn); row.addStretch()
            v.addLayout(row)
            return v
        self._present("notify", "warn", build, 440, lambda c, l: (l.heightForWidth(c.width()) if l.hasHeightForWidth() else l.sizeHint().height()) + 24)
        self._dismiss.start(60000)

    # ------------------------------------------------------------------ generating pill (idle island while a picture is being made)
    def _layout_gen_pill(self):
        self._clear_gen_pill()
        if self.mode != "idle" or not self._gen_jobs:
            return
        from .dotmatrix import DotMatrix
        iw, ih = self._idle_size()
        r = self._target_rect(iw, ih)
        side = ih - 6
        d = DotMatrix(n=5, pal=self._pal(), color=self._accent(), parent=self, caption=False, speed=1.6, rounded=False)
        d.setFixedSize(side, side)
        d.move(int(r.left() + 8), int(r.top() + 3))
        d.show()
        self._gen_dots = d
        lab = QLabel("Creating image…", self)
        lab.setFont(theme.font(8.5)); lab.setStyleSheet(f"color:{self._pal()['muted']}; background: transparent;")
        lab.move(int(r.left() + 12 + side), int(r.top() + (ih - lab.sizeHint().height()) / 2))
        lab.show()
        self._gen_label = lab

    def _on_image_event(self, ev):
        t, job = ev.get("type"), ev.get("job")
        if t == "image_start":
            self._gen_jobs.add(job)
            if self.mode == "idle":
                self.show_idle()
            return
        if t in ("image_done", "image_error"):
            self._gen_jobs.discard(job)
            if self.mode == "chat":
                return                                         # the chat bubble's own card shows the reveal
            if self.mode == "result" and self._result_job == job:
                return                                         # the open card follows its job by itself (dots dissolve into the picture)
            from Backend.Result import Result
            if t == "image_done":
                self.show_result(Result("Your picture is ready.", icon="image", speak=False,
                                        card={"type": "generating", "job": job, "prompt": ev.get("prompt", ""), "reveal": True}))
            else:
                self.show_result(Result.error(ev.get("error", "The image didn't work out.")))

    # ------------------------------------------------------------------ engine hooks
    def _on_track(self, tr):
        self._track = tr
        if self.mode == "widget" and getattr(self, "_music_panel", None) is not None:
            try:
                self._music_panel.set_track(tr)
            except RuntimeError:
                self._music_panel = None
        if self.mode == "idle":
            iw, ih = self._idle_size()
            self._morph_to(iw, ih, duration=260, overshoot=False)
            self._sync_beat()

    def _on_state(self, state):
        self._speaking = state == "speaking"
        if self._wave is not None and self.mode == "result":
            self._wave.setVisible(self._speaking)
        if hasattr(self, "_stop_btn") and self.mode == "result":
            try:
                self._stop_btn.setVisible(self._speaking)
            except RuntimeError:
                pass
        if not self.enabled:
            return
        if self.mode == "chat" and self._chat is not None:       # the chat stays open: show progress inside it
            if state == "thinking":
                self._chat.set_busy(True, self._think_text or "Thinking…")
            elif state == "speaking":
                self._chat.set_status("Speaking…")
                self._chat_activity()
            elif state in ("idle", "error"):
                self._chat.set_busy(False)
                self._chat_activity()
            elif state == "listening":
                self.show_listening()
            return
        if state == "listening":
            self.show_listening()
        elif state == "thinking":
            if self.mode != "thinking":
                self.show_thinking(self._think_text or "Thinking…")
        elif state == "idle":
            if self.mode in ("listening", "thinking"):
                self.collapse()
            elif self.mode == "result" and not self._gen_hold:
                self._dismiss.start(int(max(2.5, self._base_secs) * 1000))
        elif state == "error" and self.mode in ("listening", "thinking"):
            self.collapse()

    def _on_thinking_text(self, text):
        self._think_text = text
        if self.mode == "chat" and self._chat is not None:
            self._chat.set_status(text)
        elif self.mode == "thinking":
            if self._think_label is not None:
                try:
                    self._think_label.setText(text if len(text) < 38 else text[:36] + "…")
                    return
                except RuntimeError:
                    pass
            self.show_thinking(text)

    def _on_level(self, v):
        if self.mode == "listening":
            for g in self._glass:
                g.set_level(v)

    def _on_user(self, text, source):
        if source == "island":
            return                                               # already echoed by the chat itself
        self._hist_add("user", text)
        if self.mode == "chat" and self._chat is not None:
            self._chat.add_message("user", text)
            self._chat.set_busy(True, "Thinking…")

    def _on_result(self, result):
        if not self.enabled or result.extra.get("quiet"):
            return
        ctype = (result.card or {}).get("type")
        if not result.extra.get("greeting"):
            self._hist_add("assistant", result.text, result.card)
        if self.mode == "chat" and self._chat is not None:
            self._chat.set_busy(False)
            self._chat.add_message("assistant", result.text, card=result.card)
            self._chat_activity()
            return
        if ctype in WIDGET_CARDS and Config.flag("IslandWidgetsOnAsk", True):
            self.show_widget(result.card, secs=10.0)
            return
        self.show_result(result)

    def _on_event(self, ev):
        if self.enabled:
            self.show_notify(ev)

    # ------------------------------------------------------------------ interaction
    def toggle_input(self):
        if self.mode == "chat":
            self.collapse()
        else:
            self._think_text = ""
            self.show_chat()

    def event(self, e):
        if e.type() == QEvent.WindowDeactivate and self.mode == "chat":
            self._chat_activity()
        return super().event(e)

    def _single_click(self):
        if self.mode == "idle":
            self.show_chat()

    def _hover_open(self):
        if self.mode == "idle" and self._hover and self._track and self._track.playing and Config.flag("IslandMusicHover", True):
            self.show_widget({"type": "music", "title": self._track.title, "artist": self._track.artist, "app": self._track.app,
                              "status": self._track.status, "position": self._track.position, "duration": self._track.duration}, secs=3.0, hover=True)

    def enterEvent(self, e):
        self._hover = True
        if self.mode in ("result", "notify", "widget"):
            self._dismiss.stop()
        if self.mode == "idle" and self._track and self._track.playing and Config.flag("IslandMusicHover", True):
            self._hover_timer.start(450)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._hover_timer.stop()
        if self.mode == "result":
            self._dismiss.start(2500)
        elif self.mode == "widget":
            self._dismiss.start(1400 if getattr(self, "_widget_hover", False) else 2500)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.mode == "idle":
                self._click_timer.start(QApplication.doubleClickInterval() + 30)   # wait: could be a double-click
            elif self.mode in ("listening",):
                self.engine.cancel()
        elif e.button() == Qt.MiddleButton and self.mode == "idle":
            import threading
            from Backend import NowPlaying, SystemControl as SC
            threading.Thread(target=lambda: NowPlaying.control("toggle") or SC.media("playpause"), daemon=True).start()
        elif e.button() == Qt.RightButton:
            self._menu(e.globalPos())
        super().mousePressEvent(e)

    def _menu(self, pos):
        pal = self._pal()
        m = QMenu(self)
        m.setStyleSheet(f"QMenu{{background:{pal['panel']}; color:{pal['text']}; border:1px solid {pal['border']}; border-radius:10px; padding:6px;}}"
                        f"QMenu::item{{padding:7px 22px 7px 12px; border-radius:6px;}} QMenu::item:selected{{background:{pal['accent']}; color:white;}}"
                        f"QMenu::separator{{height:1px; background:{pal['border']}; margin:5px 4px;}}")
        m.addAction("Chat", self.show_chat)
        w = m.addMenu("Widgets")
        w.setStyleSheet(m.styleSheet())
        w.addAction("Music", lambda: self.show_widget({"type": "music", "title": getattr(self._track, "title", ""), "artist": getattr(self._track, "artist", ""),
                                                       "app": getattr(self._track, "app", ""), "status": getattr(self._track, "status", "stopped"),
                                                       "position": getattr(self._track, "position", 0), "duration": getattr(self._track, "duration", 0)}, 12))
        w.addAction("Reminders", lambda: self._ask_widget("calendar"))
        w.addAction("System", lambda: self.show_widget({"type": "system"}, 12))
        w.addAction("Weather", lambda: self._ask_widget("weather"))
        m.addSeparator()
        muted = self.engine.muted or not Config.flag("IslandSpeak", False)
        m.addAction("Allow Jarvis to speak here" if muted else "Keep replies silent", lambda: self._voice_toggled(muted))
        m.addAction("Open Jarvis", self.openMainRequested.emit)
        m.addAction("Hide the island", lambda: (Config.save({"IslandEnabled": "Off"}), self.reload_settings()))
        m.exec_(pos)

    def _ask_widget(self, kind):
        """Widgets that need data run the same request a person would type."""
        self.engine.submit({"calendar": "what are my reminders", "weather": "what's the weather"}[kind], "island", echo=False)

    def mouseDoubleClickEvent(self, e):
        """Double-click anywhere on the island opens the main window."""
        if e.button() == Qt.LeftButton:
            self._click_timer.stop()
            if self.mode in ("result", "notify", "widget"):
                self.openChatRequested.emit()
            elif self.mode != "chat":
                self.openMainRequested.emit()
            if self.mode != "idle":
                self.collapse()
        e.accept()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.engine.cancel() if self.mode in ("listening", "thinking") else None
            self.collapse()
        else:
            super().keyPressEvent(e)


def island_shape_path(r: QRectF, shape: str, idle_h: float) -> QPainterPath:
    """The island's outline. Pill: a rounded rectangle. Notch: attached to the top edge - the idle 'bowl' of the design blends smoothly into a
    full panel with concave shoulders as it grows (also used by the Customize preview)."""
    path = QPainterPath()
    if shape != "Notch":
        rad = min(r.height() / 2, 30)
        path.addRoundedRect(r, rad, rad)
        return path
    t = max(0.0, min(1.0, (r.height() - idle_h - 4) / 46.0))        # 0 = idle bowl, 1 = full panel
    S = min(18.0, max(6.0, r.height() / 3.0))
    rb = min(26.0, r.height() / 2.0)
    P0r, segr = DynamicIsland._cubics_rect(r.left(), r.right(), r.bottom(), S, rb)
    P0b, segb = DynamicIsland._cubics_bowl(r.center().x(), r.width(), max(18.0, r.width() * 0.36), r.height())
    P0 = (_lerp(P0b[0], P0r[0], t), _lerp(P0b[1], P0r[1], t))
    path.moveTo(*P0)
    for cb, cr in zip(segb, segr):
        pts = [(_lerp(b[0], rr[0], t), _lerp(b[1], rr[1], t)) for b, rr in zip(cb, cr)]
        path.cubicTo(pts[0][0], pts[0][1], pts[1][0], pts[1][1], pts[2][0], pts[2][1])
    path.closeSubpath()
    return path
