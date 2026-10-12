# -*- coding: utf-8 -*-
"""Main HUD window: custom title bar, navigation rail, pages, status banner and toasts."""
import math

from PyQt5.QtCore import QPoint, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PyQt5.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QSizeGrip,
                             QStackedWidget, QVBoxLayout, QWidget)

from Backend import Config, LLM
from . import icons, theme
from .chat import ToastHost
from .chatpage import ChatPage
from .control import ControlPage
from .home import HomePage
from .settings import SettingsPage
from .skills import SkillsPage
from .widgets import IconButton, NavButton, Pill


class Backdrop(QWidget):
    """Dark gradient + faint tactical grid + accent glow."""

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, theme.col("bg")); g.setColorAt(1, theme.col("bg2"))
        p.fillRect(self.rect(), g)
        p.setPen(QPen(QColor(255, 255, 255, 8), 1))
        for x in range(0, w, 44):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, 44):
            p.drawLine(0, y, w, y)
        c = theme.col("accent")
        for cx, cy, r in ((0, 0, 520), (w, h, 620)):
            rg = QRadialGradient(cx, cy, r)
            rg.setColorAt(0, QColor(c.red(), c.green(), c.blue(), 34)); rg.setColorAt(1, QColor(c.red(), c.green(), c.blue(), 0))
            p.fillRect(self.rect(), rg)


class TitleBar(QWidget):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setFixedHeight(48)
        lay = QHBoxLayout(self); lay.setContentsMargins(16, 0, 8, 0); lay.setSpacing(6)
        self.logo = QLabel(); lay.addWidget(self.logo)
        self.name = QLabel(); self.name.setFont(theme.font(13, True, spacing=5)); lay.addWidget(self.name)
        lay.addSpacing(18)
        self.ai = Pill("AI", "muted"); self.wake = Pill("Wake", "muted")
        lay.addWidget(self.ai); lay.addWidget(self.wake)
        lay.addStretch(1)
        self.mute = IconButton("volume-2", "Mute / unmute Jarvis's voice", 18, box=36); self.mute.setCheckable(True)
        self.island = IconButton("maximize", "Toggle Dynamic Island", 18, box=36); self.island.setCheckable(True)
        self.mn = IconButton("minus", "Minimize", 18, box=36)
        self.mx = IconButton("square", "Maximize", 16, box=36)
        self.cl = IconButton("x", "Hide to tray", 18, box=36, danger=True)
        for b in (self.mute, self.island, self.mn, self.mx, self.cl):
            lay.addWidget(b)
        self.mn.clicked.connect(win.showMinimized)
        self.mx.clicked.connect(self.toggle_max)
        self.cl.clicked.connect(win.hide)
        self._drag = None
        self.refresh()

    def refresh(self):
        self.logo.setPixmap(icons.pixmap("cpu", theme.C["accent"], 24))
        self.name.setText(Config.assistant_name().upper())
        self.name.setStyleSheet(f"color:{theme.C['text']};")
        for b in (self.mute, self.island, self.mn, self.mx, self.cl):
            b.refresh()

    def toggle_max(self):
        self.win.showNormal() if self.win.isMaximized() else self.win.showMaximized()

    def mouseDoubleClickEvent(self, e):
        self.toggle_max()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPos() - self.win.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton and not self.win.isMaximized():
            self.win.move(e.globalPos() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def paintEvent(self, _):
        p = QPainter(self)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, theme.col("accent", 120)); g.setColorAt(0.5, theme.col("border")); g.setColorAt(1, theme.col("border", 0))
        p.fillRect(0, self.height() - 1, self.width(), 1, g)


class MainWindow(QMainWindow):
    quitRequested = pyqtSignal()
    commandRequested = pyqtSignal(str)
    quietCommand = pyqtSignal(str)
    micRequested = pyqtSignal()
    settingsApplied = pyqtSignal()
    islandToggled = pyqtSignal(bool)

    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self.setWindowTitle("Jarvis HUD")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.resize(1360, 840); self.setMinimumSize(1020, 680)

        central = Backdrop(); self.setCentralWidget(central)
        outer = QVBoxLayout(central); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        self.title = TitleBar(self); outer.addWidget(self.title)
        body = QHBoxLayout(); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(0); outer.addLayout(body, 1)

        rail = QFrame(); rail.setFixedWidth(72); rail.setStyleSheet(f"QFrame{{background:{theme.C['bg']};}}")
        rl = QVBoxLayout(rail); rl.setContentsMargins(4, 12, 4, 12); rl.setSpacing(2)
        self.nav = []
        for i, (ic, tip) in enumerate((("home", "Home"), ("message-square", "Chat"), ("monitor", "Displays & windows"),
                                       ("grid", "Commands"), ("settings", "Settings"))):
            b = NavButton(ic, tip); b.clicked.connect(lambda _=False, k=i: self.go(k)); rl.addWidget(b); self.nav.append(b)
        rl.addStretch(1)
        self.mic = IconButton("mic", "Talk to Jarvis", 24, color=theme.C["accent"], box=48)
        self.mic.clicked.connect(self.micRequested.emit)
        rl.addWidget(self.mic, 0, Qt.AlignHCenter)
        body.addWidget(rail)

        col = QVBoxLayout(); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(0); body.addLayout(col, 1)
        self.banner = QFrame(); self.banner.setFixedHeight(40)
        bl = QHBoxLayout(self.banner); bl.setContentsMargins(22, 0, 14, 0)
        self.banner_ic = QLabel(); self.banner_txt = QLabel(); self.banner_txt.setFont(theme.font(10, True))
        self.banner_btn = QPushButton("Open settings"); self.banner_btn.setProperty("kind", "ghost"); self.banner_btn.setCursor(Qt.PointingHandCursor)
        self.banner_btn.clicked.connect(lambda: self.go(4))
        bl.addWidget(self.banner_ic); bl.addWidget(self.banner_txt, 1); bl.addWidget(self.banner_btn)
        col.addWidget(self.banner)
        self.stack = QStackedWidget(); col.addWidget(self.stack, 1)

        self.home = HomePage(engine); self.chat = ChatPage(engine); self.control = ControlPage(engine)
        self.skills = SkillsPage(); self.settings = SettingsPage(engine)
        for pg in (self.home, self.chat, self.control, self.skills, self.settings):
            self.stack.addWidget(pg)

        self.grip = QSizeGrip(self); self.grip.setFixedSize(16, 16)
        self.toasts = ToastHost(self)

        # wiring
        self.home.micClicked.connect(self.micRequested.emit)
        self.chat.micClicked.connect(self.micRequested.emit)
        self.home.commandRequested.connect(self.quietCommand.emit)
        self.chat.sendRequested.connect(self.commandRequested.emit)
        self.skills.commandRequested.connect(lambda t: (self.go(1), self.commandRequested.emit(t)))
        self.control.toast.connect(self.toasts.show_toast)
        self.title.mute.toggled.connect(self._mute)
        self.title.island.toggled.connect(self._island)
        self.settings.saved.connect(self._settings_saved)

        e = engine
        e.stateChanged.connect(self._state)
        e.levelChanged.connect(lambda v: (self.home.orb.set_level(v), self.chat.on_level(v)))
        e.userSaid.connect(self._user)
        e.assistantSaid.connect(self._result)
        e.notify.connect(self.toasts.show_toast)
        e.activity.connect(self.home.add_activity)
        e.wakeStatus.connect(self._wake_status)

        self.title.island.setChecked(Config.flag("IslandEnabled", True))
        self.go(0)
        self.refresh_status()
        self._t = QTimer(self); self._t.timeout.connect(self.refresh_status); self._t.start(5000)

    # ------------------------------------------------------------ nav
    def go(self, i):
        self.stack.setCurrentIndex(i)
        for k, b in enumerate(self.nav):
            b.setChecked(k == i)
        if i == 1:
            self.chat.focus_input()

    def resizeEvent(self, e):
        self.grip.move(self.width() - 18, self.height() - 18)
        super().resizeEvent(e)

    # ---------------------------------------------------------- status
    def refresh_status(self):
        ok = LLM.configured()
        self.title.ai.set("AI online" if ok else "AI offline", "ok" if ok else "warn")
        self.banner.setVisible(not ok)
        if not ok:
            c = theme.C["warn"]
            self.banner.setStyleSheet(f"QFrame{{background:rgba(255,185,56,26); border-bottom:1px solid {c};}} QLabel{{background:transparent;}}")
            self.banner_ic.setPixmap(icons.pixmap("alert-triangle", c, 18))
            self.banner_txt.setText("AI brain not connected - local commands (apps, windows, volume, timers…) still work. Add a free Groq key to chat.")

    def _wake_status(self, s):
        m = {"listening": ("Wake word on", "ok"), "off": ("Wake word off", "muted"), "offline": ("Wake: offline", "warn"),
             "error": ("Wake: mic issue", "err"), "fallback": ("Wake: fallback", "warn")}
        t, k = m.get(s, (s, "muted"))
        self.title.wake.set(t, k)

    def _state(self, s):
        self.home.set_state(s); self.chat.on_state(s)
        self.mic.set_name("mic-off" if s == "listening" else "mic")

    def _user(self, text, source):
        self.chat.on_user(text, source); self.home.set_live(f"“{text}”")

    def _result(self, r):
        self.chat.on_result(r)
        self.home.set_live(r.text)

    def _mute(self, muted):
        self.engine.set_muted(muted)
        self.title.mute.set_name("volume-x" if muted else "volume-2")

    def _island(self, on):
        Config.save({"IslandEnabled": "On" if on else "Off"})
        self.islandToggled.emit(on)

    def _settings_saved(self):
        self.apply_theme()
        self.toasts.show_toast("success", "Settings saved", "Your changes are active.")
        self.refresh_status()
        self.settingsApplied.emit()

    def apply_theme(self):
        QApplication.instance().setStyleSheet(theme.stylesheet())
        self.title.refresh(); self.home.refresh_theme()
        for b in self.nav:
            b.update()
        self.mic.refresh(); self.update()
        for w in self.findChildren(QWidget):
            w.update()

    def closeEvent(self, e):
        e.ignore(); self.hide()    # close button hides to tray; Quit lives in the tray menu
