# -*- coding: utf-8 -*-
"""DISPLAYS & WINDOWS: live multi-monitor map and per-window control (focus / minimise / maximise / snap / move)."""
import threading

from PyQt5.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt5.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from Backend import WindowControl as WC
from . import icons, theme
from .theme import col
from .widgets import HudPanel, IconButton


class DisplayMap(QWidget):
    """Draws every monitor to scale with its windows."""
    windowClicked = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mons, self.wins, self._hit = [], [], []
        self.setMinimumHeight(210)

    def set_data(self, mons, wins):
        self.mons, self.wins = mons, wins
        self.update()

    def mousePressEvent(self, e):
        for r, hwnd in reversed(self._hit):
            if r.contains(e.pos()):
                self.windowClicked.emit(hwnd); return

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        self._hit = []
        if not self.mons:
            p.setPen(col("muted")); p.setFont(theme.font(11))
            p.drawText(self.rect(), Qt.AlignCenter, "No display data")
            return
        minx = min(m["x"] for m in self.mons); miny = min(m["y"] for m in self.mons)
        maxx = max(m["x"] + m["w"] for m in self.mons); maxy = max(m["y"] + m["h"] for m in self.mons)
        W, H = maxx - minx, maxy - miny
        pad = 16
        s = min((self.width() - 2 * pad) / W, (self.height() - 2 * pad) / H)
        ox = (self.width() - W * s) / 2; oy = (self.height() - H * s) / 2
        for m in self.mons:
            r = QRectF(ox + (m["x"] - minx) * s + 3, oy + (m["y"] - miny) * s + 3, m["w"] * s - 6, m["h"] * s - 6)
            p.setPen(QPen(col("accent"), 2)); p.setBrush(col("bg", 255)); p.drawRoundedRect(r, 6, 6)
            p.setPen(col("accent", 200)); p.setFont(theme.font(9, True, spacing=2))
            p.drawText(r.adjusted(10, 6, 0, 0), Qt.AlignTop | Qt.AlignLeft, f"DISPLAY {m['index']}{'  ★' if m.get('primary') else ''}")
            p.setFont(theme.font(8)); p.drawText(r.adjusted(10, 22, 0, 0), Qt.AlignTop | Qt.AlignLeft, f"{m['w']}×{m['h']}")
        for w in self.wins:
            if w["min"]:
                continue
            l, t, r_, b = w["rect"]
            r = QRectF(ox + (l - minx) * s, oy + (t - miny) * s, (r_ - l) * s, (b - t) * s)
            r = r.intersected(QRectF(0, 0, self.width(), self.height()))
            c = col("ok") if w["active"] else col("accent2")
            p.setPen(QPen(c, 1.4)); p.setBrush(QColor(c.red(), c.green(), c.blue(), 46)); p.drawRoundedRect(r, 4, 4)
            p.setPen(col("text")); p.setFont(theme.font(8))
            p.drawText(r.adjusted(5, 3, -3, -2), Qt.AlignTop | Qt.AlignLeft, p.fontMetrics().elidedText(w["process"].replace(".exe", ""), Qt.ElideRight, int(r.width()) - 8))
            self._hit.append((r, w["hwnd"]))


class WindowRow(QFrame):
    def __init__(self, w, mons, page):
        super().__init__()
        self.w = w
        lay = QHBoxLayout(self); lay.setContentsMargins(12, 8, 8, 8); lay.setSpacing(10)
        proc = w["process"].replace(".exe", "") or "app"
        badge = QLabel(proc[:1].upper()); badge.setFixedSize(34, 34); badge.setAlignment(Qt.AlignCenter)
        badge.setFont(theme.font(12, True))
        accent = theme.C["ok"] if w["active"] else theme.C["accent"]
        badge.setStyleSheet(f"background:{theme.C['panel2']}; border:1px solid {accent}; border-radius:17px; color:{accent};")
        col_ = QVBoxLayout(); col_.setSpacing(0)
        t = QLabel(w["title"] if len(w["title"]) < 70 else w["title"][:68] + "…"); t.setFont(theme.font(10.5, True))
        state = "minimized" if w["min"] else ("maximized" if w["max"] else "windowed")
        sub = QLabel(f"{proc.title()}  ·  Display {w['monitor']}  ·  {state}" + ("  ·  ACTIVE" if w["active"] else ""))
        sub.setFont(theme.font(9)); sub.setProperty("role", "muted")
        col_.addWidget(t); col_.addWidget(sub)
        lay.addWidget(badge); lay.addLayout(col_, 1)
        h = w["hwnd"]
        b = IconButton("external-link", "Bring to front", 17, box=34); b.clicked.connect(lambda: page.act(WC.focus, h)); lay.addWidget(b)
        b = IconButton("minus", "Minimize", 17, box=34); b.clicked.connect(lambda: page.act(WC.minimize, h)); lay.addWidget(b)
        b = IconButton("maximize-2", "Maximize", 17, box=34); b.clicked.connect(lambda: page.act(WC.maximize, h)); lay.addWidget(b)
        b = IconButton("columns", "Snap…", 17, box=34); b.clicked.connect(lambda: self._snap_menu(b, page)); lay.addWidget(b)
        if len(mons) > 1:
            b = IconButton("monitor", "Move to display…", 17, box=34); b.clicked.connect(lambda: self._move_menu(b, mons, page)); lay.addWidget(b)
        b = IconButton("x", "Ask to close (the app will ask to save first)", 17, box=34, danger=True)
        b.clicked.connect(lambda: page.act(WC.close_window, h)); lay.addWidget(b)

    def _snap_menu(self, btn, page):
        m = QMenu(self)
        for label, key in (("Left half", "left"), ("Right half", "right"), ("Top half", "top"), ("Bottom half", "bottom"),
                           ("Top-left", "top-left"), ("Top-right", "top-right"), ("Bottom-left", "bottom-left"),
                           ("Bottom-right", "bottom-right"), ("Center", "center"), ("Full screen", "full")):
            m.addAction(label, lambda k=key: page.act(lambda hw: WC.snap(hw, k), self.w["hwnd"], raw=True))
        m.exec_(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _move_menu(self, btn, mons, page):
        m = QMenu(self)
        for mon in mons:
            a = m.addAction(f"Display {mon['index']}" + (" (main)" if mon.get("primary") else ""),
                            lambda i=mon["index"]: page.act(lambda hw: WC.move_to_monitor(hw, i), self.w["hwnd"], raw=True))
            if mon["index"] == self.w["monitor"]:
                a.setEnabled(False)
        m.exec_(btn.mapToGlobal(btn.rect().bottomLeft()))

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        c = col("ok" if self.w["active"] else "border")
        p.setBrush(col("panel", 200)); p.setPen(QPen(c, 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 10, 10)


class ControlPage(QWidget):
    dataReady = pyqtSignal(list, list)
    toast = pyqtSignal(str, str, str)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        root = QVBoxLayout(self); root.setContentsMargins(22, 18, 22, 18); root.setSpacing(14)
        head = QHBoxLayout()
        t = QLabel("DISPLAYS & WINDOWS"); t.setProperty("role", "caps")
        head.addWidget(t); head.addStretch()
        self.count = QLabel(""); self.count.setProperty("role", "muted"); head.addWidget(self.count)
        for ic, tip, fn in (("refresh-cw", "Refresh", self.refresh), ("monitor", "Show desktop", lambda: self.act(lambda: WC.show_desktop(), None, raw=True)),
                            ("repeat", "Alt-Tab", lambda: self.act(lambda: WC.alt_tab(), None, raw=True)),
                            ("arrow-right-circle", "Next virtual desktop", lambda: self.act(lambda: WC.virtual_desktop("right"), None, raw=True)),
                            ("arrow-left-circle", "Previous virtual desktop", lambda: self.act(lambda: WC.virtual_desktop("left"), None, raw=True))):
            b = IconButton(ic, tip, 19, box=38); b.clicked.connect(fn); head.addWidget(b)
        root.addLayout(head)

        mp = HudPanel("Display layout", "monitor")
        self.map = DisplayMap(); mp.body.addWidget(self.map)
        root.addWidget(mp)

        wp = HudPanel("Open windows", "layout")
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        self.host = QWidget(); self.host.setStyleSheet("background:transparent;")
        self.rows = QVBoxLayout(self.host); self.rows.setContentsMargins(0, 0, 6, 0); self.rows.setSpacing(6); self.rows.addStretch(1)
        self.scroll.setWidget(self.host)
        wp.body.addWidget(self.scroll)
        root.addWidget(wp, 1)

        self.map.windowClicked.connect(lambda h: self.act(WC.focus, h))
        self.dataReady.connect(self._apply)
        self._timer = QTimer(self); self._timer.timeout.connect(self.refresh); self._timer.setInterval(2500)
        self._busy = False

    def showEvent(self, e):
        self.refresh(); self._timer.start(); super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop(); super().hideEvent(e)

    # ---- data (worker thread so the UI never freezes)
    def refresh(self):
        if self._busy:
            return
        self._busy = True

        def work():
            try:
                if WC.IS_WIN:
                    mons = [dict(index=m.index, x=m.x, y=m.y, w=m.w, h=m.h, primary=m.primary) for m in WC.list_monitors()]
                    wins = [dict(hwnd=w.hwnd, title=w.title, process=w.process, monitor=w.monitor, min=w.minimized, max=w.maximized,
                                 active=w.active, rect=w.rect) for w in WC.list_windows()]
                else:   # preview mode on non-Windows: show Qt screens, no windows
                    mons = [dict(index=i, x=s.geometry().x(), y=s.geometry().y(), w=s.geometry().width(), h=s.geometry().height(),
                                 primary=s is QGuiApplication.primaryScreen())
                            for i, s in enumerate(sorted(QGuiApplication.screens(), key=lambda s: s.geometry().x()), 1)]
                    wins = []
                self.dataReady.emit(mons, wins)
            except Exception as e:
                self.toast.emit("error", "Window list failed", str(e)[:120])
                self.dataReady.emit([], [])
        threading.Thread(target=work, daemon=True).start()

    def _apply(self, mons, wins):
        self._busy = False
        self._mons = mons
        self.map.set_data(mons, wins)
        self.count.setText(f"{len(mons)} display{'s' if len(mons) != 1 else ''}  ·  {len(wins)} windows")
        while self.rows.count() > 1:
            it = self.rows.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        if not WC.IS_WIN:
            msg = QLabel(WC.UNSUPPORTED + "\nThis is a layout preview using your current screens."); msg.setProperty("role", "muted"); msg.setAlignment(Qt.AlignCenter)
            self.rows.insertWidget(0, msg)
            return
        for w in sorted(wins, key=lambda w: (w["monitor"], w["min"], w["title"].lower())):
            self.rows.insertWidget(self.rows.count() - 1, WindowRow(w, mons, self))

    def act(self, fn, hwnd, raw=False):
        try:
            res = fn(hwnd) if hwnd is not None else fn()
            if raw and isinstance(res, tuple) and not res[0]:
                self.toast.emit("warn", "Window control", res[1])
        except Exception as e:
            self.toast.emit("error", "Window control failed", str(e)[:120])
        QTimer.singleShot(350, self.refresh)
