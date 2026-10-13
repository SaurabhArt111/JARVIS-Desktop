# -*- coding: utf-8 -*-
"""HOME: the HUD dashboard - system gauges, reactor orb, quick actions, activity and timers."""
import datetime
import os
import threading
import time

import psutil
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget, QFrame, QSizePolicy

from Backend import Config, SystemControl
from . import icons, theme
from PyQt5.QtGui import QFont
from .widgets import Card as HudPanel, Divider, Gauge, IconButton, Orb, Sparkline, _STATE_LABEL


def _lbl(text="", pt=None, bold=False, role=None, mono=False, spacing=0, color=None):
    l = QLabel(text)
    l.setFont(theme.font(pt, bold, mono, spacing))
    if role:
        l.setProperty("role", role)
    if color:
        l.setStyleSheet(f"color:{theme.C[color]}; background:transparent;")
    return l


class HomePage(QWidget):
    micClicked = pyqtSignal()
    commandRequested = pyqtSignal(str)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        root = QHBoxLayout(self); root.setContentsMargins(22, 18, 22, 18); root.setSpacing(18)

        # ------------------------------------------------------------ left
        left = QVBoxLayout(); left.setSpacing(16)
        sysp = HudPanel("System", "cpu")
        grid = QGridLayout(); grid.setSpacing(6)
        self.g_cpu, self.g_ram = Gauge("CPU", "accent"), Gauge("RAM", "accent2")
        self.g_disk, self.g_x = Gauge("DISK", "warn"), Gauge("GPU", "ok")
        for i, g in enumerate((self.g_cpu, self.g_ram, self.g_disk, self.g_x)):
            grid.addWidget(g, i // 2, i % 2)
        sysp.body.addLayout(grid)
        self.batt = _lbl("", 9.5, color="muted")
        sysp.body.addWidget(self.batt)
        left.addWidget(sysp)

        netp = HudPanel("Network", "activity")
        self.up_l, self.dn_l = _lbl("↑  Upload  0 KB/s", 10, True, color="ok"), _lbl("↓  Download  0 KB/s", 10, True, color="accent")
        self.up_s, self.dn_s = Sparkline("ok"), Sparkline("accent")
        for w in (self.dn_l, self.dn_s, self.up_l, self.up_s):
            netp.body.addWidget(w)
        left.addWidget(netp)

        self.disp = HudPanel("Displays", "monitor")
        self.disp_list = QVBoxLayout(); self.disp_list.setSpacing(4)
        self.disp.body.addLayout(self.disp_list)
        left.addWidget(self.disp)
        left.addStretch(1)
        lw = QWidget(); lw.setLayout(left); lw.setFixedWidth(340)
        root.addWidget(lw)

        # ---------------------------------------------------------- center
        mid = QVBoxLayout(); mid.setSpacing(4)
        self.clock = QLabel(); self.clock.setFont(theme.font(46, weight=QFont.Light)); self.clock.setStyleSheet(f"color:{theme.C['text']}; background:transparent;")
        self.clock.setAlignment(Qt.AlignCenter)
        self.date = _lbl("", 11, False, role="muted")
        self.date.setAlignment(Qt.AlignCenter)
        mid.addWidget(self.clock); mid.addWidget(self.date)
        self.orb = Orb(); self.orb.clicked.connect(self.micClicked.emit)
        mid.addWidget(self.orb, 1)
        self.state_l = _lbl("Ready", 14, True, color="accent"); self.state_l.setAlignment(Qt.AlignCenter)
        self.live = _lbl("", 11, color="muted"); self.live.setAlignment(Qt.AlignCenter); self.live.setWordWrap(True)
        self.hint = _lbl("", 9.5, color="muted"); self.hint.setAlignment(Qt.AlignCenter)
        mid.addWidget(self.state_l); mid.addWidget(self.live); mid.addWidget(self.hint)
        qa = HudPanel("Quick actions", "zap")
        row = QHBoxLayout(); row.setSpacing(4)
        actions = [("volume-x", "Mute / unmute", "toggle mute"), ("volume-1", "Volume down", "volume down"), ("volume-2", "Volume up", "volume up"),
                   ("moon", "Brightness down", "brightness down"), ("sun", "Brightness up", "brightness up"),
                   ("skip-back", "Previous track", "previous track"), ("play-circle", "Play / pause", "play pause"),
                   ("skip-forward", "Next track", "next track"), ("camera", "Screenshot", "take a screenshot"),
                   ("monitor", "Show desktop", "show desktop"), ("lock", "Lock PC", "lock screen"), ("cloud", "Weather", "what's the weather")]
        self._qa_buttons = []
        for ic, tip, cmd in actions:
            b = IconButton(ic, tip, 20, box=42)
            b.clicked.connect(lambda _=False, c=cmd: self.commandRequested.emit(c))
            row.addWidget(b); self._qa_buttons.append(b)
        row.addStretch(0)
        qa.body.addLayout(row)
        mid.addWidget(qa)
        mw = QWidget(); mw.setLayout(mid)
        root.addWidget(mw, 1)

        # ----------------------------------------------------------- right
        right = QVBoxLayout(); right.setSpacing(16)
        act = HudPanel("Activity", "list")
        self.act_box = QVBoxLayout(); self.act_box.setSpacing(6)
        act.body.addLayout(self.act_box)
        self.act_empty = _lbl("No activity yet. Say “Jarvis” and give me a command.", 10, role="muted"); self.act_empty.setWordWrap(True)
        self.act_box.addWidget(self.act_empty)
        act.body.addStretch(1)
        right.addWidget(act, 3)
        tp = HudPanel("Timers & reminders", "clock")
        self.tm_box = QVBoxLayout(); self.tm_box.setSpacing(6)
        tp.body.addLayout(self.tm_box); tp.body.addStretch(1)
        right.addWidget(tp, 2)
        rw = QWidget(); rw.setLayout(right); rw.setFixedWidth(340)
        root.addWidget(rw)

        # ----------------------------------------------------------- timers
        self._net_last = psutil.net_io_counters(); self._gpu = None
        self._tick = QTimer(self); self._tick.timeout.connect(self._update); self._tick.start(1000)
        self._gpu_t = QTimer(self); self._gpu_t.timeout.connect(self._poll_gpu); self._gpu_t.start(3000)
        self.g_cpu.setToolTip("CPU load\nHow busy the processor is right now.")
        self.g_ram.setToolTip("Memory\nRAM currently in use.")
        self.g_disk.setToolTip("Disk\nSpace used on your main drive.")
        self.g_x.setToolTip("GPU or battery\nGraphics load (NVIDIA) or battery level.")
        self.orb.setToolTip("Talk to Jarvis\nClick to start or stop listening.")
        self._update(); self._poll_gpu(); self.refresh_displays(); self.set_hint()

    # --------------------------------------------------------------- live
    def set_hint(self):
        w = Config.wake_words()
        hk = Config.get("Hotkey", "ctrl+alt+j").upper().replace("+", " + ")
        self.hint.setText(f"Say “{' / '.join(x.title() for x in w[:2])}”   ·   press {hk}   ·   or click the orb")

    def set_state(self, state):
        self.orb.set_state(state)
        key = {"idle": "accent", "listening": "accent", "thinking": "accent2", "speaking": "accent", "error": "err"}[state]
        self.state_l.setText(_STATE_LABEL[state])
        self.state_l.setStyleSheet(f"color:{theme.C[key]}; background:transparent;")
        if state == "idle":
            QTimer.singleShot(2500, lambda: self.engine.state == "idle" and self.live.setText(""))

    def set_live(self, text):
        self.live.setText(text if len(text) < 90 else text[:88] + "…")

    def _poll_gpu(self):
        def work():
            self._gpu = SystemControl.gpu_percent()
        threading.Thread(target=work, daemon=True).start()

    def _update(self):
        n = datetime.datetime.now()
        self.clock.setText(n.strftime("%H:%M"))
        self.date.setText(n.strftime("%A, %d %B %Y"))
        self.g_cpu.set_value(psutil.cpu_percent())
        vm = psutil.virtual_memory()
        self.g_ram.set_value(vm.percent, f"{vm.used / 2**30:.1f}/{vm.total / 2**30:.0f} GB")
        try:
            d = psutil.disk_usage(os.path.abspath(os.sep))
            self.g_disk.set_value(d.percent, f"{d.used / 2**30:.0f}/{d.total / 2**30:.0f} GB")
        except Exception:
            self.g_disk.set_value(None)
        if self._gpu is not None:
            self.g_x.label = "GPU"; self.g_x.set_value(self._gpu)
        else:
            b = psutil.sensors_battery()
            if b:
                self.g_x.label = "BATTERY"; self.g_x.set_value(b.percent, "charging" if b.power_plugged else "")
            else:
                self.g_x.label = "GPU"; self.g_x.set_value(None)
        b = psutil.sensors_battery()
        self.batt.setText(f"Battery {b.percent:.0f}% {'· charging' if b.power_plugged else ''}" if b else "")
        cur = psutil.net_io_counters()
        up, dn = (cur.bytes_sent - self._net_last.bytes_sent) / 1024, (cur.bytes_recv - self._net_last.bytes_recv) / 1024
        self._net_last = cur
        self.up_s.push(up); self.dn_s.push(dn)
        fmt = lambda v: f"{v:,.0f} KB/s" if v < 1024 else f"{v / 1024:.1f} MB/s"
        self.up_l.setText(f"↑  Upload  {fmt(up)}"); self.dn_l.setText(f"↓  Download  {fmt(dn)}")
        self._refresh_timers()

    def _refresh_timers(self):
        while self.tm_box.count():
            it = self.tm_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        timers = self.engine.scheduler.active_timers()
        rem = self.engine.scheduler.upcoming()[:3]
        for t in timers[:3]:
            left = max(0, int(t["ends"] - time.time()))
            r = QHBoxLayout(); w = QWidget(); w.setLayout(r); r.setContentsMargins(0, 0, 0, 0)
            ic = QLabel(); ic.setPixmap(icons.pixmap("clock", theme.C["warn"], 16)); r.addWidget(ic)
            r.addWidget(_lbl(t["label"], 10.5)); r.addStretch()
            r.addWidget(_lbl(f"{left // 60:02d}:{left % 60:02d}", 12, True, mono=True, color="warn"))
            self.tm_box.addWidget(w)
        for rm in rem:
            r = QHBoxLayout(); w = QWidget(); w.setLayout(r); r.setContentsMargins(0, 0, 0, 0)
            ic = QLabel(); ic.setPixmap(icons.pixmap("bell", theme.C["accent"], 16)); r.addWidget(ic)
            tx = _lbl(rm["text"][:26], 10.5); r.addWidget(tx); r.addStretch()
            r.addWidget(_lbl(rm["when"][5:].replace("T", " "), 9.5, role="muted"))
            self.tm_box.addWidget(w)
        if not timers and not rem:
            self.tm_box.addWidget(_lbl("Nothing scheduled. Try “set a timer for 10 minutes”.", 10, role="muted"))

    def refresh_displays(self):
        while self.disp_list.count():
            it = self.disp_list.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        screens = sorted(QGuiApplication.screens(), key=lambda s: (s.geometry().x(), s.geometry().y()))
        prim = QGuiApplication.primaryScreen()
        for i, s in enumerate(screens, 1):
            g = s.geometry(); dpr = s.devicePixelRatio()
            r = QHBoxLayout(); w = QWidget(); w.setLayout(r); r.setContentsMargins(0, 0, 0, 0)
            ic = QLabel(); ic.setPixmap(icons.pixmap("monitor", theme.C["accent"] if s is prim else theme.C["muted"], 16)); r.addWidget(ic)
            r.addWidget(_lbl(f"Display {i}" + ("  ★" if s is prim else ""), 10.5, s is prim)); r.addStretch()
            r.addWidget(_lbl(f"{int(g.width() * dpr)}×{int(g.height() * dpr)}", 9.5, role="muted"))
            self.disp_list.addWidget(w)

    # ----------------------------------------------------------- activity
    def add_activity(self, icon, text, ok=True):
        if self.act_empty is not None:
            self.act_empty.hide(); self.act_empty.deleteLater(); self.act_empty = None
        r = QHBoxLayout(); w = QFrame(); w.setLayout(r); r.setContentsMargins(0, 2, 0, 2); r.setSpacing(10)
        ic = QLabel(); ic.setPixmap(icons.pixmap(icon if icons.exists(icon) else "check-circle", theme.C["ok" if ok else "err"], 16))
        ic.setFixedWidth(18); r.addWidget(ic, 0, Qt.AlignTop)
        t = _lbl(text, 10); t.setWordWrap(True); r.addWidget(t, 1)
        r.addWidget(_lbl(datetime.datetime.now().strftime("%H:%M"), 9, role="muted"), 0, Qt.AlignTop)
        self.act_box.insertWidget(0, w)
        while self.act_box.count() > 7:
            old = self.act_box.takeAt(self.act_box.count() - 1)
            if old.widget():
                old.widget().deleteLater()

    def refresh_theme(self):
        for b in self._qa_buttons:
            b.refresh()
        self.clock.setStyleSheet(f"color:{theme.C['text']}; background:transparent;")
        self.set_hint()
