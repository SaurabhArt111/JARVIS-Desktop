# -*- coding: utf-8 -*-
"""Dynamic Island: an always-on-top pill at the top-centre of the active display that morphs between
listening, thinking, results (with rich cards), notifications and type-to-ask - like Siri on iPhone."""
import sys

from PyQt5.QtCore import (QEvent, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, pyqtProperty, pyqtSignal,
                          QParallelAnimationGroup, QPoint)
from PyQt5.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen, QRegion, QPainterPath, QRadialGradient
from PyQt5.QtWidgets import (QApplication, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QVBoxLayout, QWidget, QFrame)

from Backend import Config, LLM
from . import cards, icons, theme
from .theme import col
from .glass import GlassOrb
from .widgets import IconButton

WIN_W, WIN_H = 620, 420
TOP = 10
GLOW = 12      # glow / hit margin around the pill
INPUT_IDLE_MS = 5000   # text box with nothing typed shrinks back to the minimal pill after this long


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
        self.mode = "hidden"
        self.accent_key = "accent"
        self._pill = QRectF((WIN_W - 120) / 2, TOP, 120, 30)
        self.enabled = True
        self._hover = False
        self._content = None
        self._speaking = False
        self._wave = None
        self._glass = []                                  # live GlassOrb widgets in the current content

        self._morph = QPropertyAnimation(self, b"pill", self)
        self._morph.setDuration(420)
        self._morph.setEasingCurve(QEasingCurve(QEasingCurve.OutBack))
        self._morph.easingCurve().setOvershoot(0.9)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(200)
        self._fade.finished.connect(self._after_fade)
        self._dismiss = QTimer(self); self._dismiss.setSingleShot(True); self._dismiss.timeout.connect(self.collapse)
        self._pending = None
        self._input_timer = QTimer(self); self._input_timer.setSingleShot(True); self._input_timer.timeout.connect(self._input_timeout)
        self._click_timer = QTimer(self); self._click_timer.setSingleShot(True); self._click_timer.timeout.connect(self._single_click)
        self.reload_settings()

        e = engine
        e.stateChanged.connect(self._on_state)
        e.levelChanged.connect(self._on_level)
        e.assistantSaid.connect(self._on_result)
        e.thinkingText.connect(self._on_thinking_text)
        e.event.connect(self._on_event)

    # --------------------------------------------------------- property
    def _get_pill(self):
        return self._pill

    def _set_pill(self, r):
        self._pill = r
        m = r.adjusted(-GLOW, -GLOW, GLOW, GLOW).toAlignedRect()
        self.setMask(QRegion(m.intersected(self.rect())))
        self.update()

    pill = pyqtProperty(QRectF, _get_pill, _set_pill)

    # ----------------------------------------------------------- config
    def reload_settings(self):
        self.enabled = Config.flag("IslandEnabled", True)
        self.idle_pill = Config.flag("IslandMini", True)
        if not self.enabled:
            self._hide_now()
        elif self.idle_pill and self.mode == "hidden":
            self.show_idle()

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

    # ------------------------------------------------------- painting
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self._pill
        rad = min(r.height() / 2, 30)
        pal = theme.island_pal()
        c = col(self.accent_key, pal=pal)
        light = QColor(pal["bg"]).lightness() > 128
        # soft outer glow
        for i in range(GLOW, 0, -2):
            a = int(6 * (1 - i / GLOW) ** 1.8) + 1
            p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), a), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-i, -i, i, i), rad + i, rad + i)
        if light:                                          # "Theme" look on a light app theme: a soft shadow under a bright pill
            for i in range(5, 0, -1):
                p.setPen(Qt.NoPen); p.setBrush(QColor(20, 30, 60, 5 * (6 - i)))
                p.drawRoundedRect(r.adjusted(-i, -i + 2, i, i + 3), rad + i, rad + i)
        p.setPen(Qt.NoPen); p.setBrush(QColor(pal["bg"]))
        p.drawRoundedRect(r, rad, rad)
        p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), (110 if light else 85) if self.mode != "idle" else 60), 1.1)); p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.6, 0.6, -0.6, -0.6), rad, rad)
        if self.mode == "idle":
            p.setPen(Qt.NoPen); p.setBrush(c)
            p.drawEllipse(r.center(), 3.5, 3.5)                # (the glow ring above makes it look like a tiny lit bead)

    # --------------------------------------------------- show / hide
    def _target_rect(self, w, h):
        return QRectF((WIN_W - w) / 2, TOP, w, h)

    def _morph_to(self, w, h, then=None, duration=420):
        self._morph.stop()
        self._morph.setDuration(duration)
        self._morph.setStartValue(self._pill)
        self._morph.setEndValue(self._target_rect(w, h))
        if then:
            def once():
                self._morph.finished.disconnect(once); then()
            self._morph.finished.connect(once)
        self._morph.start()

    def _ensure_visible(self):
        if not self.isVisible():
            self._place()
            self._pill = self._target_rect(120, 30)
            self._set_pill(self._pill)
            self.setWindowOpacity(0.0)
            self.show()
            self._fade.stop(); self._fade.setStartValue(0.0); self._fade.setEndValue(1.0); self._fade.start()
        elif self._fade.endValue() == 0.0 and self._fade.state() == QPropertyAnimation.Running:
            self._fade.stop(); self._fade.setStartValue(self.windowOpacity()); self._fade.setEndValue(1.0); self._fade.start()
        self.raise_()

    def _clear_content(self):
        if self._content is not None:
            self._content.hide(); self._content.deleteLater(); self._content = None
        self._wave = None
        self._glass = []

    def _present(self, mode, accent, builder, w, h_fn, duration=420):
        """Common pipeline: fade old content -> morph pill -> fade in new content."""
        if not self.enabled:
            return
        self.mode, self.accent_key = mode, accent
        self._dismiss.stop()
        self._input_timer.stop()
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
        content.move(int((WIN_W - w) / 2 + 18), TOP + 4)
        content.hide()
        self._content = content
        self.update()

        def reveal():
            if self._content is content:
                fx = QGraphicsOpacityEffect(content); content.setGraphicsEffect(fx)
                content.show()
                a = QPropertyAnimation(fx, b"opacity", content); a.setDuration(180); a.setStartValue(0); a.setEndValue(1)
                a.finished.connect(lambda: content.setGraphicsEffect(None)); a.start(); content._a = a
        self._morph_to(w, h, reveal, duration)

    def show_idle(self):
        if not self.enabled:
            return
        self.mode, self.accent_key = "idle", "accent"
        self._clear_content()
        self._ensure_visible()
        self._morph_to(64, 22, duration=300)

    def collapse(self):
        self._dismiss.stop()
        if self.mode in ("hidden", "idle"):
            return
        if self.idle_pill and self.enabled:
            self.show_idle()
            return
        self.mode = "hidden"
        self._clear_content()
        self._morph_to(120, 30, duration=260)
        self._fade.stop(); self._fade.setStartValue(self.windowOpacity()); self._fade.setEndValue(0.0)
        QTimer.singleShot(120, self._fade.start)

    def _after_fade(self):
        if self.windowOpacity() <= 0.01 and self.mode == "hidden":
            self.hide()

    def _hide_now(self):
        self._dismiss.stop(); self.mode = "hidden"; self._clear_content(); self.hide()

    # ------------------------------------------------------ builders
    def _pal(self):
        return theme.island_pal()

    def _orb(self, state, size=46):
        """A small crystal orb for the island's rows (shares the level with the ribbon next to it)."""
        o = GlassOrb(pal=self._pal(), interactive=False)       # (a light island gives it a dark glass stage automatically)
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

    def show_listening(self):
        def build(c):
            lay = self._row(c)
            lay.addWidget(self._orb("listening"))
            t = QLabel("Listening…"); t.setFont(theme.font(11.5, True)); t.setStyleSheet(f"color:{self._pal()['text']};")
            lay.addWidget(t, 1)
            lay.addWidget(self._ribbon("listening"))
            return lay
        self._present("listening", "accent", build, 360, lambda c, l: 60)

    def show_thinking(self, text="Thinking…"):
        def build(c):
            lay = self._row(c)
            lay.addWidget(self._orb("thinking"))
            t = QLabel(text if len(text) < 38 else text[:36] + "…"); t.setFont(theme.font(11, False)); t.setStyleSheet(f"color:{self._pal()['muted']};")
            lay.addWidget(t, 1)
            lay.addWidget(self._ribbon("thinking", 84, 30))
            return lay
        self._present("thinking", "accent2", build, 380, lambda c, l: 60, duration=360)

    def show_input(self):
        def build(c):
            lay = self._row(c)
            lay.addWidget(self._glyph("search", "accent"))
            ed = QLineEdit(); ed.setPlaceholderText(f"Ask {Config.assistant_name()} anything…")
            ed.setStyleSheet(f"QLineEdit{{background:transparent; border:none; color:{self._pal()['text']}; font-size:15px; padding:6px;}}")
            ed.returnPressed.connect(lambda: self._submit(ed.text()))
            ed.textChanged.connect(lambda _t: self._input_activity())
            ed.installEventFilter(self)                     # double-click on the empty box opens the app
            self._edit = ed
            lay.addWidget(ed, 1)
            mic = IconButton("mic", "Speak\nTalk instead of typing.", 18, color=self._pal()["muted"], box=34); mic.clicked.connect(self.micRequested.emit)
            go = IconButton("arrow-up-circle", "Send\nSend your message (Enter).", 22, color=self._pal()["accent"], box=36); go.clicked.connect(lambda: self._submit(ed.text()))
            lay.addWidget(mic); lay.addWidget(go)
            return lay
        self._present("input", "accent", build, 480, lambda c, l: 58)
        self._input_timer.start(INPUT_IDLE_MS + 500)       # (+ the morph animation time)
        QTimer.singleShot(480, self._focus_input)

    def _focus_input(self):
        if self.mode == "input" and getattr(self, "_edit", None):
            try:
                from Backend import WindowControl as WC
                if WC.IS_WIN:
                    WC.focus(int(self.winId()))
            except Exception:
                pass
            self.activateWindow(); self._edit.setFocus()

    def _submit(self, text):
        text = text.strip()
        if text:
            self.submitText.emit(text)

    def show_result(self, result):
        card = result.card
        prov = result.extra.get("provider")
        compact_types = ("level", "timer", "window", "info", "notify", "shot")
        compact = bool(card) and card.get("type") in compact_types and result.ok
        key = "err" if not result.ok else ("warn" if result.kind == "blocked" else "accent")
        if result.kind == "blocked":
            key = "warn"

        def build(c):
            v = QVBoxLayout(c); v.setContentsMargins(8, 6, 8, 6); v.setSpacing(8)
            top = QHBoxLayout(); top.setSpacing(10)
            top.addWidget(self._glyph(result.icon if icons.exists(result.icon) else "cpu", key, 20))
            name = QLabel(Config.assistant_name() + (f"  ·  via {LLM.NAMES.get(prov, prov)}" if prov and result.kind == 'chat' else '')); name.setFont(theme.font(9, True)); name.setStyleSheet(f"color:{self._pal()[key]};")
            top.addWidget(name)
            self._wave = self._ribbon("speaking", 64, 22)                 # flowing light while Jarvis talks
            self._wave.setVisible(self._speaking)
            top.addWidget(self._wave)
            top.addStretch(1)
            if not compact or True:
                cp = IconButton("copy", "Copy\nCopy this answer.", 14, color=self._pal()["muted"], box=26)
                from PyQt5.QtGui import QGuiApplication as G
                cp.clicked.connect(lambda: G.clipboard().setText(result.text))
                top.addWidget(cp)
                op = IconButton("message-square", "Open in app\nSee this in the chat window.", 14, color=self._pal()["muted"], box=26); op.clicked.connect(self.openChatRequested.emit)
                top.addWidget(op)
                self._stop_btn = IconButton("volume-x", "Stop speaking\nSilence this answer.", 14, color=self._pal()["muted"], box=26); self._stop_btn.clicked.connect(self.stopRequested.emit)
                self._stop_btn.setVisible(self._speaking)
                top.addWidget(self._stop_btn)
                x = IconButton("x", "Dismiss\nClose this card.", 14, color=self._pal()["muted"], box=26); x.clicked.connect(self.collapse)
                top.addWidget(x)
            v.addLayout(top)
            cw = cards.build(card, pal=self._pal(), auto=True) if card else None
            if not compact and not (card and card.get('type') in ('items',)) and not (card and card.get('type') == 'browse' and result.kind == 'action'):
                body = QLabel(result.text); body.setWordWrap(True); body.setFont(theme.font(11)); body.setStyleSheet(f"color:{self._pal()['text']};")
                body.setTextInteractionFlags(Qt.TextSelectableByMouse)
                v.addWidget(body)
            if cw is not None and hasattr(cw, 'interacting'):          # a slider is being dragged: never dismiss under the finger
                cw.interacting.connect(lambda on: self._dismiss.stop() if on else self._dismiss.start(2600))
            if cw is not None and hasattr(cw, 'finished'):
                cw.finished.connect(lambda _m: self._dismiss.start(1800))     # browser card opened -> tidy away
            if cw:
                holder = QFrame(); holder.setObjectName("cardholder"); holder.setStyleSheet(f"QFrame#cardholder{{background:{self._pal()['panel2']}; border-radius:12px;}}")
                hl = QVBoxLayout(holder); hl.setContentsMargins(12, 10, 12, 10); hl.addWidget(cw); v.addWidget(holder)
            return v

        def height(c, lay):
            return min(WIN_H - 40, lay.heightForWidth(c.width()) + 22) if lay.hasHeightForWidth() else min(WIN_H - 40, lay.sizeHint().height() + 22)

        w = 470 if not compact else (500 if (card and card.get('type') == 'shot') else 400)
        if card and card.get('type') == 'browse':
            w = 500
        long_text = len(result.text)
        w = 520 if long_text > 160 and not compact else w
        self._present("result", key, build, w, height)
        is_level = bool(card) and card.get("type") == "level"
        base = 6.0 if is_level else 3.8 if compact else max(5.0, min(24.0, 2.5 + long_text * 0.05))
        if card and card.get('type') == 'browse':
            base = 14.0 if card.get('auto_secs') else 30.0
        spoken = result.speak and not getattr(self.engine, "muted", False) and result.kind != "info" and self.engine.speak_replies or result.speak
        self._base_secs = base
        self._dismiss.start(int((base + (long_text * 0.075 if spoken and not compact else 0)) * 1000))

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

    # ---------------------------------------------------- engine hooks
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
        if state == "listening":
            self.show_listening()
        elif state == "thinking":
            if self.mode != "thinking":
                self.show_thinking(getattr(self, "_think_text", "Thinking…"))
        elif state == "idle":
            if self.mode in ("listening", "thinking"):
                self.collapse()
            elif self.mode == "result":
                self._dismiss.start(int(max(2.5, getattr(self, "_base_secs", 4)) * 1000))
        elif state == "error" and self.mode in ("listening", "thinking"):
            self.collapse()

    def _on_thinking_text(self, text):
        self._think_text = text
        if self.mode == "thinking":
            self.show_thinking(text)

    def _on_level(self, v):
        if self.mode == "listening":
            for g in self._glass:
                g.set_level(v)

    def _on_result(self, result):
        if self.enabled and not result.extra.get("quiet"):
            self.show_result(result)

    def _on_event(self, ev):
        if self.enabled:
            self.show_notify(ev)

    # --------------------------------------------------- interaction
    def toggle_input(self):
        if self.mode == "input":
            self.collapse()
        else:
            self._think_text = ""
            self.show_input()

    # ------------------------------------------------ input idle / clicks
    def _input_activity(self):
        """The user typed / hovered: keep the text box open a bit longer."""
        if self.mode == "input":
            self._input_timer.start(INPUT_IDLE_MS)

    def _input_empty(self):
        ed = getattr(self, "_edit", None)
        try:
            return not (ed and ed.text().strip())
        except RuntimeError:
            return True

    def _input_timeout(self):
        """Nothing was typed for a few seconds -> go back to the minimal pill (never throw away typed text)."""
        if self.mode == "input" and self._input_empty() and not self._hover:
            self.collapse()

    def event(self, e):
        if e.type() == QEvent.WindowDeactivate and self.mode == "input" and self._input_empty():
            QTimer.singleShot(1500, self._input_timeout)           # clicked elsewhere with nothing typed
        return super().event(e)

    def eventFilter(self, obj, ev):
        try:
            if ev.type() == QEvent.MouseButtonDblClick and obj is getattr(self, "_edit", None) and self._input_empty():
                self.openMainRequested.emit()
                self.collapse()
                return True
        except RuntimeError:
            pass
        return super().eventFilter(obj, ev)

    def _single_click(self):
        if self.mode == "idle":
            self.show_input()

    def enterEvent(self, e):
        self._hover = True
        if self.mode in ("result", "notify"):
            self._dismiss.stop()
        if self.mode == "input":
            self._input_timer.stop()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        if self.mode == "result":
            self._dismiss.start(2500)
        if self.mode == "input":
            self._input_timer.start(INPUT_IDLE_MS)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.mode == "idle":
                self._click_timer.start(QApplication.doubleClickInterval() + 30)   # wait: could be a double-click
            elif self.mode == "listening":
                self.engine.cancel()
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        """Double-click anywhere on the island opens the main window."""
        if e.button() == Qt.LeftButton:
            self._click_timer.stop()
            if self.mode in ("result", "notify"):
                self.openChatRequested.emit()
            else:
                self.openMainRequested.emit()
            if self.mode in ("idle", "input"):
                if self.mode == "input":
                    self.collapse()
            else:
                self.collapse()
        e.accept()          # (don't call super: Qt would turn it back into a single press)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.engine.cancel() if self.mode in ("listening", "thinking") else None
            self.collapse()
        else:
            super().keyPressEvent(e)
