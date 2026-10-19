# -*- coding: utf-8 -*-
"""Customize page building blocks:

    OrbOptionsCard   - every option of the selected orb, generated from orbopts.SCHEMA, with presets and "Reset to defaults".
                       Changes reach every orb on screen immediately (Home page, previews, the island).
    IslandDesigner   - how the Dynamic Island looks and behaves (shape, idle display, listening look, sizes, collapse time ...)
                       with a live preview of Idle / Music / Listening / Chat drawn by the island's own shape code.
"""
import math
import time

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (QColorDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from Backend import Config
from . import islandwidgets, orbopts, theme
from .flow import FlowLayout
from .settings import Segmented
from .widgets import Card, Switch

PRESETS = {
    "Glass": [("Floating sheets (new)", {"look": "Sheets", "bubble": False, "ribbon": "Flow", "fringe": True}),
              ("Glass bead (classic)", {"look": "Classic", "bubble": True, "ribbon": "Flow", "fringe": True}),
              ("Sheets in a bead", {"look": "Sheets", "bubble": True, "ribbon": "Flow", "fringe": True}),
              ("Equaliser", {"ribbon": "Bars", "bubble": False}),
              ("Thin line", {"ribbon": "Line", "bubble": False, "thickness": 80})],
    "Particles": [("Classic dark stage", {"background": "Black", "count": 700, "color": "Accent"}),
                  ("Floating sphere", {"background": "Transparent", "count": 700}),
                  ("Dense & fast", {"count": 1100, "spin": 200, "dot": 80}),
                  ("Rainbow", {"color": "Rainbow", "background": "Black"})],
    "Aura": [("Liquid glass", {"palette": "Accent", "blobs": 4, "shine": True, "sparks": True}),
             ("Aurora", {"palette": "Aurora", "blobs": 5}),
             ("Sunset", {"palette": "Sunset", "blobs": 4}),
             ("Calm", {"palette": "Ocean", "blobs": 3, "sparks": False, "ripples": False, "speed": 60})],
    "Reactor": [("Full reactor", {"rings": 3, "ticks": True, "bars": True, "core": "Glow"}),
                ("Minimal", {"rings": 1, "ticks": False, "bars": False, "core": "Hollow"}),
                ("Solid core", {"core": "Solid", "rings": 2})],
}


def _drop(w):
    """Remove a widget NOW (hide + detach) - deleteLater alone leaves it painted until the event loop gets to it."""
    if w is not None:
        w.hide()
        w.setParent(None)
        w.deleteLater()


def _muted(text, size=9):
    l = QLabel(text)
    l.setProperty("role", "muted")
    l.setFont(theme.font(size))
    l.setWordWrap(True)
    return l


class _Slider(QWidget):
    changed = pyqtSignal(int)

    def __init__(self, lo, hi, value, unit="", width=210):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.s = QSlider(Qt.Horizontal)
        self.s.setRange(lo, hi)
        self.s.setValue(int(value))
        self.s.setFixedWidth(width)
        self.unit = unit
        self.val = QLabel(f"{int(value)}{unit}")
        self.val.setMinimumWidth(48)
        self.val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.val.setFont(theme.font(9.5, True))
        lay.addWidget(self.s)
        lay.addWidget(self.val)
        self.s.valueChanged.connect(self._ch)

    def _ch(self, v):
        self.val.setText(f"{v}{self.unit}")
        self.changed.emit(v)

    def set(self, v):
        self.s.blockSignals(True)
        self.s.setValue(int(v))
        self.s.blockSignals(False)
        self.val.setText(f"{int(v)}{self.unit}")


class _ColorButton(QPushButton):
    changed = pyqtSignal(str)

    def __init__(self, value):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(92, 30)
        self.value = value
        self.clicked.connect(self._pick)
        self._paint()

    def _paint(self):
        c = QColor(self.value)
        fg = "#000" if c.lightness() > 140 else "#FFF"
        self.setText(self.value.upper())
        self.setStyleSheet(f"QPushButton{{background:{self.value}; color:{fg}; border:1px solid {theme.C['border']}; border-radius:15px; font-weight:600;}}")

    def set(self, v):
        self.value = v
        self._paint()

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.value), self, "Choose a colour", QColorDialog.DontUseNativeDialog)
        if c.isValid():
            self.value = c.name()
            self._paint()
            self.changed.emit(self.value)


def _row(title, tip, control):
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 3, 0, 3)
    lay.setSpacing(14)
    left = QVBoxLayout()
    left.setSpacing(1)
    t = QLabel(title)
    t.setFont(theme.font(10.5, True))
    left.addWidget(t)
    if tip:
        left.addWidget(_muted(tip, 8.5))
    lay.addLayout(left, 1)
    lay.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)
    return w


# ======================================================================================== orb options
class OrbOptionsCard(Card):
    def __init__(self):
        super().__init__("Customize this orb", "sliders")
        self.style = "Glass"
        self.controls = {}
        self.pre = QWidget()
        self.pre_l = FlowLayout(self.pre, 0, 8)
        self.pre.setLayout(self.pre_l)
        self.body.addWidget(self.pre)
        self.form = QVBoxLayout()
        self.form.setSpacing(2)
        self.body.addLayout(self.form)
        foot = QHBoxLayout()
        self.reset_btn = QPushButton("Reset to defaults")
        self.reset_btn.setProperty("kind", "ghost")
        self.reset_btn.setCursor(Qt.PointingHandCursor)
        self.reset_btn.setToolTip("Reset to defaults\nPuts every option of this orb back to how it came. Nothing else changes.")
        self.reset_btn.clicked.connect(self._reset)
        foot.addWidget(self.reset_btn)
        foot.addStretch(1)
        self.body.addLayout(foot)
        orbopts.bus.changed.connect(self._external)
        self.set_style("Glass")

    def set_style(self, style):
        self.style = style
        self.set_title(f"Customize the {style} orb")
        while self.pre_l.count():
            it = self.pre_l.takeAt(0)
            _drop(it.widget())
        for name, vals in PRESETS.get(style, []):
            b = QPushButton(name)
            b.setProperty("kind", "chip")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"{name}\nApply this preset. You can still tweak every option afterwards.")
            b.clicked.connect(lambda _=False, v=vals: self._preset(v))
            self.pre_l.addWidget(b)
        while self.form.count():
            it = self.form.takeAt(0)
            _drop(it.widget())
        self.controls = {}
        cur = orbopts.get(style)
        for o in orbopts.SCHEMA[style]:
            k, kind, val = o["key"], o["kind"], cur[o["key"]]
            if kind == "choice":
                c = Segmented(o["options"], val)
                c.changed.connect(lambda v, key=k: self._set(key, v))
            elif kind == "switch":
                c = Switch(bool(val))
                c.toggled.connect(lambda v, key=k: self._set(key, bool(v)))
            elif kind == "slider":
                c = _Slider(o["lo"], o["hi"], val, o.get("unit", ""))
                c.changed.connect(lambda v, key=k: self._set(key, int(v)))
            else:
                c = _ColorButton(val)
                c.changed.connect(lambda v, key=k: self._set(key, v))
            self.controls[k] = c
            row = _row(o["label"], o.get("tip", ""), c)
            self.form.addWidget(row)
            row.setProperty("opt", k)
        self._visibility()

    def _visibility(self):
        """Hide options that do not matter right now (the custom colour only when 'Custom' is chosen)."""
        cur = orbopts.get(self.style)
        for i in range(self.form.count()):
            w = self.form.itemAt(i).widget()
            if w is None:
                continue
            key = w.property("opt")
            if key == "custom":
                mode = cur.get("color", cur.get("palette"))
                w.setVisible(mode == "Custom")

    def _set(self, key, value):
        orbopts.set(self.style, key, value)
        self._visibility()

    def _preset(self, vals):
        for k, v in vals.items():
            orbopts.set(self.style, k, v)
        self._sync()

    def _reset(self):
        orbopts.reset(self.style)
        self._sync()

    def _external(self, style):
        if style == self.style:
            self._sync()

    def _sync(self):
        cur = orbopts.get(self.style)
        for o in orbopts.SCHEMA[self.style]:
            c, v = self.controls.get(o["key"]), cur[o["key"]]
            if c is None:
                continue
            if isinstance(c, Segmented):
                c.set(v)
            elif isinstance(c, Switch):
                c.blockSignals(True); c.setChecked(bool(v)); c.blockSignals(False); c._pos = 1.0 if v else 0.0; c.update()
            elif isinstance(c, _Slider):
                c.set(v)
            elif isinstance(c, _ColorButton):
                c.set(v)
        self._visibility()


# ======================================================================================== island designer
class _Stage(QWidget):
    """A mini desktop strip with the island on it, drawn with the island's own shape code."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(190)
        self.kind = "Idle"
        self.beat = islandwidgets.BeatModel(38)
        self._t = time.perf_counter()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)
        self.orb = None

    def _tick(self):
        if not self.isVisible():
            return
        now = time.perf_counter()
        self._demo_level = 0.0
        self.beat.step(min(0.08, now - self._t), True)
        self._t = now
        self.update()

    def paintEvent(self, _):
        from .island import IDLE_H, IDLE_W, WAVE_H, WAVE_W, island_shape_path
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.island_pal()
        acc = Config.get("IslandAccent", "").strip()
        accent = QColor(acc) if acc and QColor(acc).isValid() else QColor(pal["accent"])
        # the "desktop"
        from PyQt5.QtGui import QLinearGradient
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor("#7FB2E5") if not theme.dark else QColor("#243a5e")); g.setColorAt(1, QColor("#C7DDF4") if not theme.dark else QColor("#101a2c"))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        shape = "Notch" if Config.get("IslandShape", "Pill").lower() == "notch" else "Pill"
        try:
            s = max(0.7, min(1.4, int(Config.get("IslandSize", "100")) / 100.0))
        except ValueError:
            s = 1.0
        top = 0 if shape == "Notch" else 14
        cx = self.width() / 2
        p.setBrush(QColor(pal["bg"]))
        if self.kind in ("Idle", "Music"):
            wave = self.kind == "Music" or Config.get("IslandIdle", "Auto") == "Wave"
            if Config.get("IslandIdle", "Auto") == "Dot" and self.kind == "Idle":
                wave = False
            w, h = (WAVE_W, WAVE_H) if wave else (IDLE_W, IDLE_H)
            w, h = w * s * 1.5, h * s * 1.5                                 # drawn 1.5x so it is easy to see
            r = QRectF(cx - w / 2, top, w, h)
            path = island_shape_path(r, shape, IDLE_H * s * 1.5)
            p.drawPath(path)
            if wave:
                p.save(); p.setClipPath(path)
                n = self.beat.n
                gap = (r.width() * (0.62 if shape == "Notch" else 0.88)) / n
                x0 = cx - gap * n / 2
                p.setPen(QPen(accent, max(1.5, gap * 0.44), Qt.SolidLine, Qt.RoundCap))
                for i, v in enumerate(self.beat.v):
                    hh = max(1.5, v * h * (0.72 if shape == "Notch" else 0.95))
                    x = x0 + gap * (i + 0.5)
                    if shape == "Notch":
                        p.drawLine(QPointF(x, r.top() + 1), QPointF(x, r.top() + 1 + hh))
                    else:
                        p.drawLine(QPointF(x, r.bottom() - 1), QPointF(x, r.bottom() - 1 - hh))
                p.restore()
            else:
                p.setPen(Qt.NoPen)
                cy = r.center().y() + (r.height() * 0.08 if shape == "Notch" else 0)
                p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 50)); p.drawEllipse(QPointF(cx, cy), 9 * s * 1.5, 9 * s * 1.5)
                p.setBrush(accent); p.drawEllipse(QPointF(cx, cy), 5.2 * s * 1.5, 5.2 * s * 1.5)
        elif self.kind == "Listening" and Config.get("IslandListenStyle", "Bar") == "Bar":
            r = QRectF(cx - 190, top, 380, 62)
            p.drawPath(island_shape_path(r, shape, 22))


class IslandDesigner(Card):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__("Dynamic Island", "maximize")
        intro = _muted("Design how the island looks and behaves. Tap the pill to chat; it folds back by itself when you stop. "
                       "Changes apply instantly, even to the island on your screen.")
        self.body.addWidget(intro)

        # ---- live preview
        self.kinds = Segmented(["Idle", "Music", "Listening", "Chat"], "Idle")
        self.kinds.changed.connect(self._show)
        pr = QHBoxLayout()
        pr.addWidget(_muted("Preview", 9))
        pr.addWidget(self.kinds)
        pr.addStretch(1)
        self.body.addLayout(pr)
        self.stage = _Stage()
        self.stack = QStackedWidget()
        self.stack.setFixedHeight(190)
        self.stack.addWidget(self.stage)                       # 0: idle / music / bar-listening drawn by _Stage
        self._orb_holder = QWidget()                           # 1: orb-only listening
        self.stack.addWidget(self._orb_holder)
        self._chat_holder = QWidget()                          # 2: chat mock
        self.stack.addWidget(self._chat_holder)
        self.body.addWidget(self.stack)

        # ---- controls
        def seg(key, options, default, title, tip):
            cur = Config.get(key, default)
            cur = next((o for o in options if o.lower() == str(cur).lower()), default)
            c = Segmented(options, cur)
            c.changed.connect(lambda v, k=key: self._save(k, v))
            self.body.addWidget(_row(title, tip, c))
            return c

        def sw(key, default, title, tip):
            c = Switch(Config.flag(key, default))
            c.toggled.connect(lambda v, k=key: self._save(k, "On" if v else "Off"))
            self.body.addWidget(_row(title, tip, c))
            return c

        self.shape = seg("IslandShape", ["Pill", "Notch"], "Pill", "Shape", "Pill floats just below the top edge. Notch hangs from the very top, like the design.")
        self.idle = seg("IslandIdle", ["Auto", "Dot", "Wave"], "Auto", "Idle display", "Auto: a lit dot - and a live beat wave while music plays. Dot / Wave force one of them.")
        self.listen = seg("IslandListenStyle", ["Bar", "Orb"], "Bar", "While listening", "Bar: an island bar with your orb and ribbon. Orb: just the orb you picked on the Home page, with no background.")
        try:
            size = int(Config.get("IslandSize", "100"))
        except ValueError:
            size = 100
        self.size = _Slider(70, 140, size, "%")
        self.size.changed.connect(lambda v: self._save("IslandSize", str(v)))
        self.body.addWidget(_row("Island size", "Idle pill / notch. 140% is the largest it can get.", self.size))
        try:
            orb = int(Config.get("IslandOrbSize", "96"))
        except ValueError:
            orb = 96
        self.orbsize = _Slider(56, 150, orb, " px")
        self.orbsize.changed.connect(lambda v: self._save("IslandOrbSize", str(v)))
        self.orbsize_row = _row("Orb size", "Height of the orb in Orb mode. 150 px is the largest.", self.orbsize)
        self.body.addWidget(self.orbsize_row)
        try:
            cs = int(float(Config.get("IslandChatCollapse", "4")))
        except ValueError:
            cs = 4
        self.collapse = _Slider(0, 15, cs, " s")
        self.collapse.changed.connect(lambda v: self._save("IslandChatCollapse", str(v)))
        self.body.addWidget(_row("Fold chat back after", "Seconds of inactivity (never while you type or Jarvis is busy). 0 = stay open until you close it.", self.collapse))
        self.hover = sw("IslandMusicHover", True, "Hover opens the music player", "Rest the pointer on the idle island while music plays to see the player.")
        self.ask = sw("IslandWidgetsOnAsk", True, "Answers as widgets", "Weather, reminders, system and music answers appear as the designed widgets.")
        self.over = sw("IslandOverFullscreen", True, "Stay above full-screen apps", "Keeps the island visible over games and videos.")
        acc_row = QHBoxLayout()
        self.accent_mode = Segmented(["Follow app", "Custom"], "Custom" if Config.get("IslandAccent", "").strip() else "Follow app")
        self.accent_btn = _ColorButton(Config.get("IslandAccent", "").strip() or "#00A3E6")
        self.accent_mode.changed.connect(self._accent_mode)
        self.accent_btn.changed.connect(lambda v: self._save("IslandAccent", v))
        acc_box = QWidget()
        al = QHBoxLayout(acc_box); al.setContentsMargins(0, 0, 0, 0); al.setSpacing(8)
        al.addWidget(self.accent_mode); al.addWidget(self.accent_btn)
        self.accent_btn.setVisible(self.accent_mode.value() == "Custom")
        self.body.addWidget(_row("Island colour", "The dot, beat wave and highlights. Follow app uses your accent colour.", acc_box))
        self._show("Idle")

    def _accent_mode(self, v):
        self.accent_btn.setVisible(v == "Custom")
        self._save("IslandAccent", self.accent_btn.value if v == "Custom" else "")

    def _save(self, key, value):
        Config.save({key: value})
        self.orbsize_row.setVisible(Config.get("IslandListenStyle", "Bar").lower() == "orb")
        self._show(self.kinds.value())
        self.changed.emit()

    def _show(self, kind):
        from .glass import GlassOrb
        from .orbs import make_orb
        self.orbsize_row.setVisible(Config.get("IslandListenStyle", "Bar").lower() == "orb")
        self.stage.kind = kind
        orb_mode = Config.get("IslandListenStyle", "Bar").lower() == "orb"
        pal = theme.island_pal()
        self.stack.setFixedHeight(190)
        if kind == "Listening":
            if orb_mode:
                self._fill(self._orb_holder, self._listening_orb)
                self.stack.setCurrentIndex(1)
            else:
                self._fill(self._orb_holder, self._listening_bar)
                self.stack.setCurrentIndex(1)
        elif kind == "Chat":
            self._fill(self._chat_holder, self._chat_mock)
            self.stack.setCurrentIndex(2)
        else:
            self.stack.setCurrentIndex(0)

    @staticmethod
    def _clear(holder):
        lay = holder.layout()
        if lay is not None:
            while lay.count():
                it = lay.takeAt(0)
                _drop(it.widget())
        return lay

    def _fill(self, holder, builder):
        lay = self._clear(holder)
        if lay is None:
            lay = QVBoxLayout(holder)
            lay.setContentsMargins(0, 0, 0, 0)
        builder(lay)

    def _listening_orb(self, lay):
        from .orbs import make_orb
        pal = theme.island_pal()
        try:
            s = max(56, min(150, int(Config.get("IslandOrbSize", "96"))))
        except ValueError:
            s = 96
        glass = Config.get("OrbStyle", "Glass").lower() == "glass"
        orb = make_orb(transparent=True, interactive=False, pal=pal)
        orb.setMinimumSize(0, 0)
        orb.setFixedSize(int(s * 1.8) if glass else s, s)
        orb.set_state("listening")
        self._demo = [orb]
        host = QWidget(); hl = QVBoxLayout(host); hl.setAlignment(Qt.AlignCenter); hl.addWidget(orb, 0, Qt.AlignCenter)
        host.setStyleSheet("background:#0B0D12; border-radius:14px;")
        lay.addWidget(host)
        self._ensure_demo()

    def _listening_bar(self, lay):
        from .glass import GlassOrb
        pal = theme.island_pal()
        host = QWidget(); host.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(host); hl.setAlignment(Qt.AlignCenter)
        bar = QWidget(); bar.setFixedSize(380, 62); bar.setStyleSheet(f"background:{pal['bg']}; border-radius:31px;")
        bl = QHBoxLayout(bar); bl.setContentsMargins(14, 8, 14, 8); bl.setSpacing(12)
        o = GlassOrb(pal=pal, interactive=False); o.setMinimumSize(0, 0); o.setFixedSize(46, 46); o.set_state("listening")
        t = QLabel("Listening…"); t.setFont(theme.font(11.5, True)); t.setStyleSheet(f"color:{pal['text']}; background:transparent;")
        r = GlassOrb(ribbon=True, pal=pal, interactive=False); r.setFixedSize(120, 34); r.set_state("listening")
        bl.addWidget(o); bl.addWidget(t, 1); bl.addWidget(r)
        hl.addWidget(bar)
        lay.addWidget(host)
        self._demo = [o, r]
        self._ensure_demo()

    def _chat_mock(self, lay):
        from .islandchat import ChatPanel
        pal = theme.island_pal()
        frame = QWidget(); frame.setStyleSheet(f"background:{pal['bg']}; border-radius:26px;")
        fl = QVBoxLayout(frame); fl.setContentsMargins(18, 6, 18, 6)
        import datetime as dt
        now = dt.datetime.now().isoformat(timespec="seconds")
        panel = ChatPanel(pal, 520, history=[("assistant", "Okay, I'll remind you to send email to Saurabh Maurya 2:30 PM today.", now, None),
                                              ("user", "Well Jarvis, how's my system?", now, None)])
        panel.set_voice(Config.flag("IslandSpeak", False), False)
        fl.addWidget(panel, 0, Qt.AlignCenter)
        panel.setFixedHeight(panel.desired_height())
        frame.setFixedHeight(panel.desired_height() + 16)
        self.stack.setFixedHeight(frame.height() + 4)
        lay.addWidget(frame)

    def _ensure_demo(self):
        if getattr(self, "_demo_timer", None) is None:
            self._demo_timer = QTimer(self)
            self._demo_timer.timeout.connect(self._drive)
            self._demo_timer.start(40)
            self._n = 0

    def _drive(self):
        if not self.isVisible():
            return
        self._n += 1
        v = max(0.0, 0.55 + 0.4 * math.sin(self._n * 0.23) * math.sin(self._n * 0.071 + 1))
        for o in getattr(self, "_demo", []):
            try:
                o.set_level(v)
            except RuntimeError:
                pass
