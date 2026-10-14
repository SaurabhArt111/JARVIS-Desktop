# -*- coding: utf-8 -*-
"""Customize page: pick the Home orb (with live previews you can put into any state) and the Dynamic Island look.

Choices apply instantly and are saved to .env straight away - no Save button needed.
"""
import math

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from Backend import Config
from . import theme
from .flow import FlowLayout
from .glass import GlassOrb
from .settings import Segmented
from .widgets import AuraOrb, Card, ParticleOrb, ReactorOrb

ORBS = [
    ("Glass", "Glass", "A crystal orb with a flowing band of light. It follows your voice and stretches into a ribbon.", GlassOrb),
    ("Reactor", "Reactor", "Arc-reactor rings and ticks that spin and pulse.", ReactorOrb),
    ("Particles", "Particles", "A 3D sphere of glowing dots that breathes.", ParticleOrb),
    ("Aura", "Aura", "A soft, calm gradient glow.", AuraOrb),
]
STATES = ["Idle", "Listening", "Thinking", "Speaking"]


class OrbTile(QFrame):
    picked = pyqtSignal(str)

    def __init__(self, key, title, desc, cls, selected):
        super().__init__()
        self.key, self.selected = key, selected
        self.setFixedWidth(250)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(f"{title}\n{desc}\nClick to use it on the Home page.")
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 14, 14, 16); lay.setSpacing(6)
        self.orb = cls()
        self.orb.setMinimumSize(0, 0); self.orb.setFixedSize(220, 200)
        self.orb.setAttribute(Qt.WA_TransparentForMouseEvents, True)      # the whole tile is the button
        lay.addWidget(self.orb, 0, Qt.AlignHCenter)
        self.t = QLabel(title); self.t.setFont(theme.font(11.5, True)); self.t.setAlignment(Qt.AlignCenter)
        self.d = QLabel(desc); self.d.setWordWrap(True); self.d.setAlignment(Qt.AlignCenter)
        self.d.setProperty("role", "muted"); self.d.setFont(theme.font(9))
        lay.addWidget(self.t); lay.addWidget(self.d)
        self.restyle()

    def set_selected(self, on):
        self.selected = on
        self.restyle()

    def restyle(self):
        C = theme.C
        border = C["accent"] if self.selected else C["border"]
        self.setObjectName("orbtile")
        self.setStyleSheet(f"QFrame#orbtile{{background:{C['panel']}; border:{2 if self.selected else 1}px solid {border}; border-radius:18px;}}"
                           f"QFrame#orbtile:hover{{border-color:{C['accent']};}} QLabel{{background:transparent; border:none;}}")
        self.t.setStyleSheet(f"color:{C['accent'] if self.selected else C['text']}; background:transparent;")
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.picked.emit(self.key)
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.selected:                                  # a check badge in the corner
            p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen); p.setBrush(QColor(theme.C["accent"]))
            p.drawEllipse(self.width() - 34, 10, 22, 22)
            x, y = self.width() - 34, 10
            p.setPen(QPen(QColor("#FFFFFF"), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPointF(x + 6, y + 11.5), QPointF(x + 10, y + 15.5), QPointF(x + 16.5, y + 7.5))


class IslandPreview(QWidget):
    """A small mock of the island's "Listening" pill, drawn with the same palette the real island will use."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(84)
        self._lay = QHBoxLayout(self); self._lay.setContentsMargins(26, 14, 26, 14); self._lay.setSpacing(12)
        self.refresh()
        self._lv = 0.0
        self._t = QTimer(self); self._t.timeout.connect(self._demo); self._t.start(40)
        self._n = 0

    def refresh(self):
        while self._lay.count():
            item = self._lay.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        pal = theme.island_pal()
        orb = GlassOrb(pal=pal, interactive=False); orb.setMinimumSize(0, 0); orb.setFixedSize(46, 46); orb.set_state("listening")
        txt = QLabel("Listening…"); txt.setFont(theme.font(11.5, True)); txt.setStyleSheet(f"color:{pal['text']}; background:transparent;")
        rib = GlassOrb(ribbon=True, pal=pal, interactive=False); rib.setFixedSize(120, 34); rib.set_state("listening")
        self._lay.addStretch(1); self._lay.addWidget(orb); self._lay.addWidget(txt); self._lay.addSpacing(30); self._lay.addWidget(rib); self._lay.addStretch(1)
        self._orbs = [orb, rib]

    def _demo(self):
        self._n += 1
        v = 0.55 + 0.4 * math.sin(self._n * 0.23) * math.sin(self._n * 0.071 + 1)
        for o in self._orbs:
            o.set_level(max(0.0, v))

    def paintEvent(self, _):
        pal = theme.island_pal()
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w = min(self.width() - 4, 400)
        r = QRectF((self.width() - w) / 2, 2, w, self.height() - 4)
        p.setPen(QPen(QColor(theme.C["border"]), 1)); p.setBrush(QColor(pal["bg"]))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)


class CustomizePage(QWidget):
    orbChosen = pyqtSignal(str)
    islandLookChanged = pyqtSignal()
    goSettings = pyqtSignal(str)

    def __init__(self, engine=None):
        super().__init__()
        self.engine = engine
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
        sc.setStyleSheet("QScrollArea{background:transparent;} QScrollArea>QWidget>QWidget{background:transparent;}")
        outer.addWidget(sc)
        body = QWidget(); sc.setWidget(body)
        col = QVBoxLayout(body); col.setContentsMargins(28, 22, 28, 28); col.setSpacing(16)

        head = QLabel("Customize"); head.setFont(theme.font(20, True)); head.setStyleSheet("background:transparent;")
        sub = QLabel("Make Jarvis look the way you like. Changes apply instantly."); sub.setProperty("role", "muted")
        col.addWidget(head); col.addWidget(sub)

        # ------------------------------------------------ Home orb
        card = Card("Home orb", "sliders")
        row = QHBoxLayout(); row.setSpacing(10)
        lab = QLabel("Preview as"); lab.setProperty("role", "muted"); lab.setFont(theme.font(9.5))
        self.state_seg = Segmented(STATES, "Listening"); self.state_seg.changed.connect(self._state)
        row.addWidget(lab); row.addWidget(self.state_seg); row.addStretch(1)
        card.body.addLayout(row)
        host = QWidget(); fl = FlowLayout(host, 0, 14); host.setLayout(fl)
        cur = (Config.get("OrbStyle", "Glass") or "Glass").lower()
        self.tiles = []
        for key, title, desc, cls in ORBS:
            t = OrbTile(key, title, desc, cls, key.lower() == cur)
            t.picked.connect(self._pick)
            fl.addWidget(t); self.tiles.append(t)
        card.body.addWidget(host)
        col.addWidget(card)

        # ------------------------------------------------ Island
        ic = Card("Dynamic Island", "maximize")
        r2 = QHBoxLayout()
        txt = QVBoxLayout(); txt.setSpacing(2)
        t1 = QLabel("Island look"); t1.setFont(theme.font(10.5, True))
        t2 = QLabel("Black is always black, like an iPhone. Theme follows your Light / Dark choice."); t2.setProperty("role", "muted"); t2.setWordWrap(True)
        txt.addWidget(t1); txt.addWidget(t2)
        self.look = Segmented(["Black", "Theme"], Config.get("IslandTheme", "Black") if Config.get("IslandTheme", "Black") in ("Black", "Theme") else "Black")
        self.look.changed.connect(self._look)
        r2.addLayout(txt, 1); r2.addWidget(self.look, 0, Qt.AlignRight | Qt.AlignVCenter)
        ic.body.addLayout(r2)
        self.preview = IslandPreview()
        ic.body.addWidget(self.preview)
        col.addWidget(ic)

        # ------------------------------------------------ more
        mc = Card("Theme, accent colour and text size", "sun")
        m = QHBoxLayout()
        ml = QLabel("Light / Dark, accent colour and font size live in Settings → Appearance."); ml.setProperty("role", "muted"); ml.setWordWrap(True)
        go = QPushButton("Open Appearance settings"); go.setCursor(Qt.PointingHandCursor); go.clicked.connect(lambda: self.goSettings.emit("look"))
        m.addWidget(ml, 1); m.addWidget(go)
        mc.body.addLayout(m)
        col.addWidget(mc)
        col.addStretch(1)

        self._n = 0
        self._tm = QTimer(self); self._tm.timeout.connect(self._drive); self._tm.start(40)
        self._state("Listening")

    # ------------------------------------------------------------------------------------ actions
    def _state(self, name):
        s = name.lower()
        for t in self.tiles:
            t.orb.set_state(s)

    def _drive(self):
        """Give the previews a believable voice level while 'Listening'."""
        if not self.isVisible():
            return
        self._n += 1
        v = max(0.0, 0.55 + 0.4 * math.sin(self._n * 0.23) * math.sin(self._n * 0.071 + 1))
        for t in self.tiles:
            t.orb.set_level(v)

    def _pick(self, key):
        for t in self.tiles:
            t.set_selected(t.key == key)
        Config.save({"OrbStyle": key})
        self.orbChosen.emit(key)

    def _look(self, v):
        Config.save({"IslandTheme": v})
        self.preview.refresh(); self.preview.update()
        self.islandLookChanged.emit()
