# -*- coding: utf-8 -*-
"""SETTINGS: searchable sections, rows with descriptions, live theme preview, unsaved-changes bar,
per-provider AI cards with live health counters, local AI (Ollama) setup, mic & voice tests, browser preferences."""
import os
import subprocess
import sys
import threading
import webbrowser

import psutil
from PyQt5.QtCore import QPropertyAnimation, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (QAbstractButton, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
                             QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from Backend import Audio, Browsers, Config, DeviceInfo, Health, LLM, TextToSpeech
from Backend.Config import DATA_DIR, LOG_DIR, log
from . import icons, theme
from .widgets import Card, IconButton, Pill, Spinner, Switch

VOICES = ["en-GB-RyanNeural", "en-GB-SoniaNeural", "en-US-GuyNeural", "en-US-JennyNeural", "en-US-AriaNeural", "en-IN-PrabhatNeural",
          "en-IN-NeerjaNeural", "en-AU-WilliamNeural", "en-CA-LiamNeural"]
SECTIONS = [("general", "General", "user"), ("ai", "AI", "cpu"), ("voice", "Voice & microphone", "mic"), ("audio", "Audio ducking", "volume-2"),
            ("images", "Images", "image"), ("island", "Island & browser", "maximize"), ("look", "Appearance", "sun"), ("safety", "Safety & data", "shield")]


class Segmented(QWidget):
    changed = pyqtSignal(str)

    def __init__(self, options, current=None):
        super().__init__()
        self.options = options
        self.cur = current if current in options else options[0]
        lay = QHBoxLayout(self); lay.setContentsMargins(3, 3, 3, 3); lay.setSpacing(2)
        self.btns = {}
        for o in options:
            b = QPushButton(o if o[:1].isupper() else o.capitalize()); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=o: self.set(v, True))
            lay.addWidget(b); self.btns[o] = b
        self.set(self.cur, False)

    def set(self, v, emit=False):
        if v not in self.options:
            return
        self.cur = v
        for o, b in self.btns.items():
            b.setChecked(o == v)
            on = o == v
            b.setStyleSheet(f"QPushButton{{border:none; border-radius:9px; padding:6px 14px; font-weight:{600 if on else 400};"
                            f"background:{theme.C['panel'] if on else 'transparent'}; color:{theme.C['accent'] if on else theme.C['muted']};}}"
                            f"QPushButton:hover{{color:{theme.C['text']};}}")
        if emit:
            self.changed.emit(v)

    def value(self):
        return self.cur

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(theme.C["bg2"])); p.setPen(QPen(QColor(theme.C["border"]), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)


class Swatches(QWidget):
    changed = pyqtSignal(str)

    def __init__(self, current):
        super().__init__()
        self.cur = current
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(8)
        self.btns = {}
        for name, (d, l, _) in theme.ACCENTS.items():
            b = QPushButton(); b.setFixedSize(30, 30); b.setCursor(Qt.PointingHandCursor); b.setToolTip(f"{name}\nUse {name.lower()} as the accent colour.")
            b.clicked.connect(lambda _=False, n=name: self.set(n, True)); lay.addWidget(b); self.btns[name] = b
        self.set(current, False)

    def set(self, name, emit=False):
        if name not in self.btns:
            return
        self.cur = name
        for n, b in self.btns.items():
            c = theme.ACCENTS[n][0 if theme.dark else 1]
            ring = f"3px solid {theme.C['text']}" if n == name else f"2px solid {theme.C['border']}"
            b.setStyleSheet(f"QPushButton{{background:{c}; border:{ring}; border-radius:15px;}}")
        if emit:
            self.changed.emit(name)

    def value(self):
        return self.cur


class Row(QWidget):
    def __init__(self, title, desc, control, key=""):
        super().__init__()
        self.search = f"{title} {desc} {key}".lower()
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 10, 0, 10); lay.setSpacing(24)
        col = QVBoxLayout(); col.setSpacing(2)
        t = QLabel(title); t.setFont(theme.font(10.5, True))
        col.addWidget(t)
        if desc:
            d = QLabel(desc); d.setWordWrap(True); d.setProperty("role", "muted"); d.setFont(theme.font(9.5)); col.addWidget(d)
        lay.addLayout(col, 1)
        lay.addWidget(control, 0, Qt.AlignVCenter | Qt.AlignRight)


class SettingsPage(QWidget):
    saved = pyqtSignal()
    themePreview = pyqtSignal(str, str, str)
    goDevice = pyqtSignal()
    goCustomize = pyqtSignal()
    goLocalAI = pyqtSignal()
    toast = pyqtSignal(str, str, str)
    # worker -> UI
    diagDone = pyqtSignal(list)
    ollamaInfo = pyqtSignal(dict)
    pullProgress = pyqtSignal(int, str)
    pullDone = pyqtSignal(bool, str)
    devicesLoaded = pyqtSignal(list)
    modelsLoaded = pyqtSignal(str, list)
    busy = pyqtSignal(str, bool)          # worker -> UI: show / hide a loader  (keys: groq, cohere, diag, ollama, pull)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.f = {}            # key -> (widget, kind)
        self.rows = []         # (Row, Card)
        self.cards = {}
        self.provider_ui = {}
        self._dirty = False
        self._loading = True
        root = QHBoxLayout(self); root.setContentsMargins(26, 22, 26, 22); root.setSpacing(22)

        # ---------------- left: search + section list
        left = QVBoxLayout(); left.setSpacing(8)
        t = QLabel("Settings"); t.setProperty("role", "h1"); left.addWidget(t)
        self.search = QLineEdit(); self.search.setPlaceholderText("Search settings…"); self.search.setClearButtonEnabled(True)
        self.search.setToolTip("Search\nType a word like “microphone”, “theme” or “API key”.")
        self.search.textChanged.connect(self._filter)
        left.addWidget(self.search)
        self.navs = {}
        for key, label, ic in SECTIONS:
            b = QPushButton("  " + label.replace("&", "&&")); b.setCursor(Qt.PointingHandCursor); b.setIcon(icons.icon(ic, theme.C["muted"], 18)); b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _=False, k=key: self._goto(k)); left.addWidget(b); self.navs[key] = (b, ic)
        left.addStretch(1)
        lw = QWidget(); lw.setLayout(left); lw.setFixedWidth(220)
        root.addWidget(lw)

        # ---------------- right: sections
        right = QVBoxLayout(); right.setSpacing(10)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.NoFrame)
        self.host = QWidget(); self.host.setObjectName("scrollhost"); self.host.setStyleSheet("QWidget#scrollhost{background:transparent;}")
        self.body = QVBoxLayout(self.host); self.body.setContentsMargins(0, 0, 10, 20); self.body.setSpacing(18)
        self.scroll.setWidget(self.host)
        right.addWidget(self.scroll, 1)
        self.dirty_bar = QFrame(); self.dirty_bar.setFixedHeight(58); self.dirty_bar.hide()
        db = QHBoxLayout(self.dirty_bar); db.setContentsMargins(20, 8, 12, 8)
        dl = QLabel("You have unsaved changes"); dl.setFont(theme.font(10.5, True)); db.addWidget(dl); db.addStretch()
        rv = QPushButton("Revert"); rv.setProperty("kind", "ghost"); rv.setCursor(Qt.PointingHandCursor); rv.clicked.connect(self.revert)
        rv.setToolTip("Revert\nThrow away your changes and go back to what is saved.")
        sv = QPushButton("Save changes"); sv.setProperty("kind", "primary"); sv.setCursor(Qt.PointingHandCursor); sv.clicked.connect(self.save)
        sv.setToolTip("Save changes\nWrite your settings and apply them straight away.")
        db.addWidget(rv); db.addWidget(sv)
        right.addWidget(self.dirty_bar)
        rw = QWidget(); rw.setLayout(right); root.addWidget(rw, 1)

        self._build()
        self.scroll.verticalScrollBar().valueChanged.connect(self._spy)
        self._loading = False
        self.diagDone.connect(self._show_diag)
        self.ollamaInfo.connect(self._show_ollama)
        self.pullProgress.connect(lambda pct, txt: (self.pull_bar.setValue(pct), self.pull_lbl.setText(txt)))
        self.pullDone.connect(self._pull_done)
        self.devicesLoaded.connect(self._fill_devices)
        self.modelsLoaded.connect(self._fill_models)
        self.busy.connect(self._set_busy)
        engine.aiHealth.connect(self.update_health)
        engine.micStateChanged.connect(self._mic_state)
        engine.levelChanged.connect(lambda v: self.meter.setValue(int(min(1, v) * 100)))
        engine.userSaid.connect(lambda t, s: self.heard.setText(f"Heard: “{t}”") if s in ("voice", "wake") and self._testing else None)
        self._testing = False
        self.update_health(Health.snapshot())
        QTimer(self).singleShot(400, self._async_loads)

    # ------------------------------------------------------------ builders
    def _card(self, key, title, icon):
        c = Card(title, icon); c.body.setSpacing(0)
        self.cards[key] = c
        self.body.addWidget(c)
        return c

    def _add(self, card, row, divider=True):
        if divider and card.body.count():
            d = QFrame(); d.setFixedHeight(1); d.setStyleSheet(f"background:{theme.C['border']};"); card.body.addWidget(d)
        card.body.addWidget(row); self.rows.append((row, card))

    def _text(self, key, title, desc, secret=False, ph="", width=260):
        e = QLineEdit(Config.get(key)); e.setPlaceholderText(ph); e.setFixedWidth(width)
        e.setToolTip(f"{title}\n{desc}")
        if secret:
            e.setEchoMode(QLineEdit.Password)
            holder = QWidget(); hl = QHBoxLayout(holder); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(4)
            eye = IconButton("eye", "Show / hide\nReveal the key while you paste it.", 16, box=32); eye.setCheckable(True)
            eye.toggled.connect(lambda on: e.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
            hl.addWidget(e); hl.addWidget(eye); ctl = holder
        else:
            ctl = e
        e.textChanged.connect(self._touch)
        self.f[key] = (e, "text")
        return Row(title, desc, ctl, key)

    def _combo(self, key, title, desc, options, editable=False, width=260):
        c = QComboBox(); c.setEditable(editable); c.addItems(options); c.setFixedWidth(width)
        cur = Config.get(key)
        if cur and c.findText(cur) < 0:
            c.addItem(cur)
        c.setCurrentText(cur or options[0]); c.setToolTip(f"{title}\n{desc}")
        c.currentTextChanged.connect(self._touch)
        self.f[key] = (c, "combo")
        return Row(title, desc, c, key)

    def _seg(self, key, title, desc, options, live=False):
        s = Segmented(options, Config.get(key) or options[0]); s.setToolTip(f"{title}\n{desc}")
        s.changed.connect(self._touch)
        if live:
            s.changed.connect(lambda _: self._preview())
        self.f[key] = (s, "seg")
        return Row(title, desc, s, key)

    def _switch(self, key, title, desc, default):
        sw = Switch(Config.flag(key, default)); sw.setToolTip(f"{title}\n{desc}")
        sw.toggled.connect(self._touch)
        self.f[key] = (sw, "switch")
        return Row(title, desc, sw, key)

    def _build(self):
        # ---------------- General
        c = self._card("general", "General", "user")
        self._add(c, self._text("Username", "Your name", "How Jarvis addresses you."))
        self._add(c, self._text("Assistantname", "Assistant name", "Shown in chat and the island."))
        self._add(c, self._text("WakeWords", "Wake words", "Say any of these to wake me. Comma-separated, e.g. jarvis,null.", ph="jarvis,null"))
        self._add(c, self._text("Hotkey", "Talk hotkey", "A global shortcut that starts listening from anywhere.", ph="ctrl+alt+j", width=180))
        self._add(c, self._text("HotkeyType", "Type hotkey", "Opens the Dynamic Island text box.", ph="ctrl+alt+k", width=180))
        self._add(c, self._text("WeatherCity", "Default weather city", "Used when you just say “what's the weather”. Leave empty to auto-detect.", ph="Auto-detect"))
        self._add(c, self._switch("StartWithWindows", "Start with Windows", "Jarvis launches by itself when you log in, quietly in the tray (no window, no greeting out loud), so the wake word works right away.", True))
        self._add(c, self._switch("EcoMode", "Save power and RAM", "While no Jarvis window is open and nothing is happening, Jarvis runs on the efficient cores and gives unused memory back to Windows. It is at full speed the moment you talk or open a window.", True))
        self._add(c, self._switch("StartMinimized", "Start in the tray", "Launch quietly without opening this window.", False))
        self._add(c, self._switch("GreetOnStart", "Greet me when Jarvis starts", "A hello that matches the time of day - “Good morning, sir”, or “You're up late” after midnight - plus a note of today's reminders.", True))
        self._add(c, self._switch("SpeakGreeting", "Speak the greeting", "Say the greeting out loud. (It stays silent when Jarvis starts in the tray.)", True))

        # ---------------- AI
        c = self._card("ai", "AI brain", "cpu")
        self._add(c, self._seg("AIMode", "Where AI runs", "Auto = quick commands on the built-in local AI, conversation by the cloud when you have a key (local as the backup). Cloud only. Local only = nothing leaves this computer.",
                               ["auto", "cloud", "local"]))
        self._add(c, self._combo("ChatProvider", "Preferred for chat", "Which AI answers your questions first.", ["auto", "builtin", "groq", "cohere", "ollama", "openai"], width=180))
        self._add(c, self._combo("DecisionProvider", "Preferred for understanding commands", "The 'router' that decides what you meant. Cohere is often best here.",
                                 ["auto", "builtin", "cohere", "groq", "ollama", "openai"], width=180))
        bc0 = self._card("ai_brain", "One brain, many tools", "zap")
        self._add(bc0, self._switch("AgentMode", "Everything goes to the chat AI first",
                                    "The AI reads what you said (fixing speech-recognition slips), decides, and calls tools - open apps, windows, reminders, notes, timers, music, search, images. "
                                    "It can do several things in one request and answer questions in the same breath. Off = the older layered routing.", True), divider=False)
        self._add(bc0, self._switch("AgentFallback", "Keep simple commands working offline",
                                    "If no AI can be reached, a built-in parser still runs plain commands (open, volume, timers, reminders) instead of failing.", True))
        self._add(bc0, self._combo("AgentMaxSteps", "Most tool rounds per request", "A safety limit so a confused AI can never loop for long. 6 is plenty.", ["3", "4", "6", "8", "10"], width=100))
        for name, label, helptxt in (("groq", "Groq", "Very fast. Free key at console.groq.com."), ("cohere", "Cohere", "Good at understanding commands. Free trial key at dashboard.cohere.com.")):
            pc = self._card("ai_" + name, label, None)
            top = QHBoxLayout()
            pill = Pill("Checking…", "muted"); cnt = QLabel(""); cnt.setProperty("role", "muted"); cnt.setFont(theme.font(9))
            test = QPushButton("Test"); test.setProperty("kind", "ghost"); test.setCursor(Qt.PointingHandCursor)
            test.setToolTip(f"Test {label}\nChecks the key, lists the models you can use and sends a tiny test message.")
            test.clicked.connect(lambda _=False, n=name: self._test(n))
            spin = Spinner(16)
            top.addWidget(pill); top.addWidget(spin); top.addWidget(cnt); top.addStretch(); top.addWidget(test)
            pc.header.insertLayout(2, top)
            self.provider_ui[name] = {"pill": pill, "count": cnt, "test": test, "result": None, "spin": spin}
            self._add(pc, self._text(f"{label}APIKey", f"{label} API key", helptxt, secret=True), divider=False)
            if name == "groq":
                mrow = self._combo("ModelName", "Model", "Pick a model your key can use. Press refresh to load the list from Groq.", [Config.get("ModelName") or "openai/gpt-oss-120b"], True)
                rf = IconButton("refresh-cw", "Load models\nAsk Groq which models your key can actually use.", 16, box=32); rf.clicked.connect(lambda: self._load_models("groq"))
                mrow.layout().insertWidget(2, rf)
                self._add(pc, mrow)
            else:
                mrow = self._combo("CohereModel", "Model", "Leave on auto to use the best available Cohere model.", ["", ], True)
                rf = IconButton("refresh-cw", "Load models\nAsk Cohere which models your key can use.", 16, box=32); rf.clicked.connect(lambda: self._load_models("cohere"))
                mrow.layout().insertWidget(2, rf)
                self._add(pc, mrow)
            res = QLabel(""); res.setWordWrap(True); res.setFont(theme.font(9.5)); res.hide()
            pc.body.addWidget(res); self.provider_ui[name]["result"] = res

        bi_card = self._card("ai_builtin", "Built-in local AI", "zap")
        row = QHBoxLayout()
        txt = QLabel("Jarvis runs small AI models by itself - no Ollama, no account, nothing leaves this PC. Install models, choose which one answers what, and "
                     "manage downloads on the Local AI page."); txt.setProperty("role", "muted"); txt.setWordWrap(True)
        go = QPushButton("Open Local AI"); go.setProperty("kind", "primary"); go.setCursor(Qt.PointingHandCursor); go.clicked.connect(self.goLocalAI.emit)
        go.setToolTip("Local AI\nModels, engine, speech recognition and other downloads.")
        row.addWidget(txt, 1); row.addWidget(go)
        w0 = QWidget(); w0.setLayout(row); bi_card.body.addWidget(w0)
        lc = self._card("ai_local", "Ollama (optional, advanced)", None)
        top = QHBoxLayout(); self.ollama_pill = Pill("Checking…", "muted"); self.ollama_spin = Spinner(16)
        top.addWidget(self.ollama_pill); top.addWidget(self.ollama_spin); top.addStretch()
        lc.header.insertLayout(2, top)
        info = QHBoxLayout(); self.ollama_txt = QLabel("Runs AI on this computer - private and works offline."); self.ollama_txt.setProperty("role", "muted"); self.ollama_txt.setWordWrap(True)
        info.addWidget(self.ollama_txt, 1)
        bs = QPushButton("Start Ollama"); bs.setProperty("kind", "ghost"); bs.setCursor(Qt.PointingHandCursor); bs.clicked.connect(self._ollama_start)
        bs.setToolTip("Start Ollama\nLaunch the local AI server if it is installed.")
        bi = QPushButton("Get Ollama"); bi.setProperty("kind", "ghost"); bi.setCursor(Qt.PointingHandCursor); bi.clicked.connect(lambda: webbrowser.open("https://ollama.com/download"))
        bi.setToolTip("Get Ollama\nOpen the Ollama download page in your browser.")
        br = IconButton("refresh-cw", "Check again\nLook for Ollama and your installed models.", 17, box=34); br.clicked.connect(self._load_ollama)
        for w in (bs, bi, br):
            info.addWidget(w)
        wrap = QWidget(); wrap.setLayout(info); lc.body.addWidget(wrap)
        self._add(lc, self._combo("OllamaModel", "Model to use", "Installed models appear here once Ollama is running.", [Config.get("OllamaModel") or "llama3.1"], True))
        ram = psutil.virtual_memory().total / 2**30
        rec = DeviceInfo.recommend_models(ram)
        rr = QHBoxLayout(); rr.setSpacing(6)
        rl = QLabel(f"Recommended for {ram:.0f} GB RAM:"); rl.setProperty("role", "muted"); rr.addWidget(rl)
        self.pull_edit = QLineEdit(rec["models"][0]); self.pull_edit.setFixedWidth(180)
        for m in rec["models"]:
            b = QPushButton(m); b.setProperty("kind", "chip"); b.setCursor(Qt.PointingHandCursor); b.setToolTip(f"{m}\nClick to fill the download box.")
            b.clicked.connect(lambda _=False, mm=m: self.pull_edit.setText(mm)); rr.addWidget(b)
        rr.addStretch()
        w2 = QWidget(); w2.setLayout(rr); lc.body.addSpacing(8); lc.body.addWidget(w2)
        pr = QHBoxLayout()
        pr.addWidget(self.pull_edit)
        self.pull_btn = QPushButton("Download model"); self.pull_btn.setProperty("kind", "primary"); self.pull_btn.setCursor(Qt.PointingHandCursor); self.pull_btn.clicked.connect(self._pull)
        self.pull_btn.setToolTip("Download model\nDownloads the model to this computer (a few GB). Nothing is removed.")
        self.pull_bar = QProgressBar(); self.pull_bar.setFixedHeight(8); self.pull_lbl = QLabel(""); self.pull_lbl.setProperty("role", "muted")
        self.pull_spin = Spinner(16)
        pr.addWidget(self.pull_btn); pr.addWidget(self.pull_spin); pr.addWidget(self.pull_bar, 1); pr.addWidget(self.pull_lbl)
        w3 = QWidget(); w3.setLayout(pr); lc.body.addSpacing(6); lc.body.addWidget(w3)

        oc = self._card("ai_other", "Other services", None)
        self._add(oc, self._text("OpenAIAPIKey", "OpenAI-compatible key", "Optional last-resort AI. Works with any OpenAI-compatible service.", True), divider=False)
        self._add(oc, self._text("OpenAIBaseURL", "Base URL", "Only change this for a different OpenAI-compatible service."))
        self._add(oc, self._text("OpenAIModel", "Model", "Model name for that service."))
        self._add(oc, self._text("SerpAPIKey", "SerpAPI key", "Optional better web search. DuckDuckGo is used without it.", True))
        dc = self._card("ai_diag", "Diagnostics", "activity")
        dr = QHBoxLayout(); b = QPushButton("Run full check"); b.setProperty("kind", "primary"); b.setCursor(Qt.PointingHandCursor)
        b.setToolTip("Run full check\nTests every AI service, shows which models work and the exact reason for any failure.")
        b.clicked.connect(lambda: self._test(None))
        rst = QPushButton("Reset error counters"); rst.setProperty("kind", "ghost"); rst.setCursor(Qt.PointingHandCursor)
        rst.setToolTip("Reset cooldowns\nForget temporary failures so every AI is tried again right away.")
        rst.clicked.connect(lambda: (Health.reset_cooldown(), [p.reset() for p in LLM.PROVIDERS.values()], self.update_health(Health.snapshot())))
        self.diag_spin = Spinner(18)
        dr.addWidget(b); dr.addWidget(rst); dr.addWidget(self.diag_spin); dr.addStretch(); w = QWidget(); w.setLayout(dr); dc.body.addWidget(w)
        self.diag_lbl = QLabel("Tip: the green/red dots above show live status. A provider that keeps failing is paused for a few minutes (cooldown) and the next AI takes over automatically.")
        self.diag_lbl.setProperty("role", "muted"); self.diag_lbl.setWordWrap(True); self.diag_lbl.setFont(theme.font(9.5)); dc.body.addWidget(self.diag_lbl)

        # ---------------- Voice & microphone
        c = self._card("voice", "Voice & microphone", "mic")
        mic = Switch(self.engine.hub.enabled); mic.setToolTip("Microphone\nThe master switch. Off = the microphone is fully released and I hear nothing.")
        mic.toggled.connect(lambda on: self.engine.set_mic(on))
        self.mic_switch = mic
        self._add(c, Row("Microphone", "Master switch. When off the microphone is released completely - nothing is listened to.", mic, "microphone mic on off"))
        self.dev_combo = QComboBox(); self.dev_combo.setFixedWidth(260); self.dev_combo.addItem("System default"); self.dev_combo.currentTextChanged.connect(self._touch)
        self.dev_combo.setToolTip("Input device\nWhich microphone to use.")
        self.f["MicDevice"] = (self.dev_combo, "device")
        self._add(c, Row("Input device", "Pick a specific microphone, or use the system default.", self.dev_combo, "microphone device"))
        tw = QWidget(); tl = QVBoxLayout(tw); tl.setContentsMargins(0, 0, 0, 0); tl.setSpacing(4)
        trow = QHBoxLayout(); self.meter = QProgressBar(); self.meter.setFixedSize(150, 8); self.meter.setRange(0, 100)
        tb = QPushButton("Test microphone"); tb.setProperty("kind", "ghost"); tb.setCursor(Qt.PointingHandCursor); tb.clicked.connect(self._test_mic)
        tb.setToolTip("Test microphone\nSay something - the bar moves and I show what I heard.")
        trow.addWidget(self.meter); trow.addWidget(tb); tl.addLayout(trow)
        self.heard = QLabel(""); self.heard.setProperty("role", "muted"); self.heard.setFont(theme.font(9)); self.heard.setMaximumWidth(300); self.heard.setWordWrap(True); tl.addWidget(self.heard)
        self.mic_status = QLabel(""); self.mic_status.setProperty("role", "muted"); self.mic_status.setFont(theme.font(9)); tl.addWidget(self.mic_status)
        self._add(c, Row("Check it works", "Press the button and speak. The bar shows your voice level.", tw, "test microphone level"))
        self._add(c, self._seg("WakeEngine", "Wake word method",
                               "Like Siri, a tiny always-on engine listens only for “Hey Jarvis” and wakes the speech recognizer after it hears it - so there are no speech-to-text "
                               "calls and almost no CPU while idle. Auto = Porcupine if you have a key, else OpenWakeWord (free, offline - Jarvis installs it for you when you pick it), else Speech "
                               "(free but sends short clips to Google). Off = hotkey / button only.",
                               ["auto", "openwakeword", "porcupine", "speech", "off"]))
        self._add(c, self._seg("WakeSensitivity", "Wake word sensitivity", "High wakes more easily (and sometimes by mistake); low needs a clearer “Hey Jarvis”.", ["low", "medium", "high"]))
        self._add(c, self._text("PORCUPINE_ACCESS_KEY", "Porcupine access key", "Optional, from console.picovoice.ai. Enables the offline wake word.", True))
        self._add(c, self._text("InputLanguage", "Speech language", "en, hi, gu …  English is recommended for commands.", width=120))
        self._add(c, self._seg("STTEngine", "Speech recognition", "Google needs internet. Whisper runs offline - Jarvis downloads what it needs when you switch to it.", ["google", "whisper"]))
        vc = QWidget(); vl = QHBoxLayout(vc); vl.setContentsMargins(0, 0, 0, 0)
        vcombo = QComboBox(); vcombo.setEditable(True); vcombo.addItems(VOICES); vcombo.setFixedWidth(210)
        cur = Config.get("AssistantVoice"); (vcombo.findText(cur) < 0 and cur) and vcombo.addItem(cur); vcombo.setCurrentText(cur or VOICES[0])
        vcombo.currentTextChanged.connect(self._touch); self.f["AssistantVoice"] = (vcombo, "combo")
        tv = QPushButton("Test"); tv.setProperty("kind", "ghost"); tv.setCursor(Qt.PointingHandCursor); tv.clicked.connect(self._test_voice)
        tv.setToolTip("Test voice\nHear how this voice sounds.")
        vl.addWidget(vcombo); vl.addWidget(tv)
        self._add(c, Row("Voice", "The voice I answer with.", vc, "voice speech tts"))
        self._add(c, self._switch("SpeakReminders", "Speak reminders and timers", "When a reminder or timer goes off, say it out loud (for example “Reminder: call mom”).", True))
        self._add(c, self._switch("SpeakReplies", "Speak replies to typed messages", "Voice requests are always answered out loud. Turn this on to hear typed ones too.", False))

        # ---------------- Audio & ducking
        c = self._card("audio", "Audio ducking", "volume-2")
        self._add(c, self._switch("DuckEnabled", "Lower other sound while Jarvis speaks",
                                  "Music, videos, calls and games fade down so Jarvis is easy to hear, then smoothly return to exactly where they were. Jarvis's own voice is never lowered.", True), divider=False)
        self._add(c, self._combo("DuckLevel", "Other sound drops to", "Percent of its normal volume that other apps keep while Jarvis talks. Lower = quieter background.",
                                 ["0", "10", "20", "30", "40", "50", "60"], width=100))
        self._add(c, self._combo("DuckFadeMs", "Fade time (ms)", "How long the fade down and back up takes. Longer feels gentler.", ["150", "250", "350", "500", "800", "1200"], width=100))
        self._add(c, self._switch("DuckWhileListening", "Also lower it while I'm listening", "Helps the microphone hear you over loud music. Off by default.", False))
        tr = QHBoxLayout()
        tb = QPushButton("Test ducking"); tb.setProperty("kind", "ghost"); tb.setCursor(Qt.PointingHandCursor)
        tb.setToolTip("Test ducking\nPlay some music, then press this: Jarvis speaks and the music dips and returns.")
        tb.clicked.connect(self._test_duck)
        tr.addWidget(tb); tr.addStretch()
        tw2 = QWidget(); tw2.setLayout(tr)
        self._add(c, Row("Try it", "Play a song or video first. If you quit Jarvis mid-sentence, your volumes are restored at the next start.", tw2, "duck test audio"))

        # ---------------- Images
        c = self._card("images", "Image generation", "image")
        self._add(c, self._seg("ImageProvider", "Service", "Auto tries Hugging Face first (best quality, needs a key) and falls back to the free Pollinations service.", ["auto", "huggingface", "pollinations"]), divider=False)
        self._add(c, self._seg("ImageQuality", "Quality", "Best starts with Qwen-Image 2512, then FLUX.1-dev, Z-Image-Turbo and FLUX.1-schnell. Fast starts with FLUX.1-schnell.", ["best", "fast"]))
        self._add(c, self._text("ImageModel", "Use one specific model", "Optional Hugging Face model id, e.g. black-forest-labs/FLUX.1-dev. Empty = the automatic ladder above.", ph="Automatic", width=260))
        self._add(c, self._combo("ImageCount", "Variations per request", "How many pictures each request makes (they are generated one after another).", ["1", "2", "3", "4"], width=100))
        self._add(c, self._combo("ImageSize", "Picture size (px)", "Length of the longest side. Bigger = more detail, slower.", ["768", "1024", "1280", "1536"], width=100))
        self._add(c, self._switch("ImageAnimation", "Show the dot-matrix animation", "The animation on the island and in chat while a picture is being made, and the dissolve into the finished image.", True))
        self._add(c, self._switch("ImageAutoOpen", "Also open finished pictures in my viewer", "They always appear in the chat and on the island. This additionally opens the file.", False))
        self._add(c, self._text("HuggingFaceAPIKey", "Hugging Face key", "Free at huggingface.co/settings/tokens (enable “Inference Providers”). Without it Jarvis uses Pollinations.", True))
        self._add(c, self._text("PollinationsAPIKey", "Pollinations key (optional)", "Raises the free service's limits. Get one at enter.pollinations.ai.", True))
        ir = QHBoxLayout()
        ib = QPushButton("Open pictures folder"); ib.setProperty("kind", "ghost"); ib.setCursor(Qt.PointingHandCursor)
        ib.setToolTip("Open pictures folder\nEvery generated picture is saved here and never overwritten.")
        ib.clicked.connect(lambda: (DATA_DIR / "Images").mkdir(parents=True, exist_ok=True) or self._open(DATA_DIR / "Images"))
        ir.addWidget(ib); ir.addStretch()
        iw = QWidget(); iw.setLayout(ir); c.body.addSpacing(8); c.body.addWidget(iw)

        # ---------------- Island & browser
        c = self._card("island", "Dynamic Island", "maximize")
        self._add(c, self._switch("IslandEnabled", "Enable the Dynamic Island", "The pill at the top of your screen that listens, thinks and shows answers.", True))
        self._add(c, self._switch("IslandMini", "Always show the mini island", "A small pill that stays at the top of your screen. Click it to type, double-click it to open Jarvis.", True))
        self._add(c, self._combo("IslandDisplay", "Show on display", "cursor = whichever screen your mouse is on.", ["cursor", "primary", "1", "2", "3", "4"], width=160))
        cb = QPushButton("Design the island…"); cb.setProperty("kind", "ghost"); cb.setCursor(Qt.PointingHandCursor)
        cb.setToolTip("Design the island\nShape (pill or notch), idle display, listening look, sizes and the chat fold-back time live on the Customize page.")
        cb.clicked.connect(self.goCustomize.emit)
        cw2 = QWidget(); cl2 = QHBoxLayout(cw2); cl2.setContentsMargins(0, 0, 0, 0); cl2.addWidget(cb)
        self._add(c, Row("Look & behaviour", "Pill or notch, beat wave, orb-only listening, sizes, chat fold-back time and widgets.", cw2, "island shape notch pill wave orb size chat collapse"))
        bc = self._card("browser", "Browser tasks", "globe")
        self._add(bc, self._seg("BrowserMode", "When a task opens a website", "Countdown = the island shows it and opens in 3 s. Ask = wait for you. Direct = open immediately.",
                                ["countdown", "ask", "direct"]), divider=False)
        pb = QWidget(); pl = QHBoxLayout(pb); pl.setContentsMargins(0, 0, 0, 0)
        self.browser_combo = QComboBox(); self.browser_combo.setFixedWidth(210); self.browser_combo.currentTextChanged.connect(self._touch)
        self.f["PreferredBrowser"] = (self.browser_combo, "browser")
        self._fill_browsers()
        ab = QPushButton("Add app…"); ab.setProperty("kind", "ghost"); ab.setCursor(Qt.PointingHandCursor); ab.clicked.connect(self._add_browser)
        ab.setToolTip("Add app\nChoose any browser or program to use for links.")
        pl.addWidget(self.browser_combo); pl.addWidget(ab)
        self._add(bc, Row("Preferred browser", "Used for links. “System default” follows Windows.", pb, "browser default chrome edge firefox"))

        # ---------------- Appearance
        c = self._card("look", "Appearance", "sun")
        self._add(c, self._seg("ThemeMode", "Theme", "System follows Windows. Changes preview instantly.", theme.MODES, live=True))
        sw = Swatches(Config.get("Accent", "Blue")); sw.changed.connect(self._touch); sw.changed.connect(lambda _: self._preview())
        self.f["Accent"] = (sw, "swatch")
        self._add(c, Row("Accent colour", "Buttons, highlights and the orb.", sw, "accent colour color"))
        self._add(c, self._seg("FontSize", "Text size", "Make everything a little smaller or larger.", list(theme.SIZES), live=True))

        # ---------------- Safety
        c = self._card("safety", "Safety & data", "shield")
        msg = QLabel("Deleting is permanently switched off. Jarvis cannot delete, erase, uninstall or clear files, folders, apps, history or data - "
                     "by voice, text or through the AI. New files never overwrite old ones, and closing an app only asks it to close, so you're still asked to save.")
        msg.setWordWrap(True); msg.setFont(theme.font(10))
        c.body.addWidget(msg); c.body.addSpacing(8)
        prot = QLabel("Also protected: terminals (Command Prompt, PowerShell, Windows Terminal) are never closed or typed into - closing one could stop Jarvis itself. "
                      "Jarvis never closes, opens-for-editing, searches or changes anything inside C:\\Windows (System32) or other system windows.")
        prot.setWordWrap(True); prot.setFont(theme.font(10)); prot.setProperty("role", "muted")
        c.body.addWidget(prot); c.body.addSpacing(10)
        br = QHBoxLayout()
        for text, tip, fn in (("Open data folder", "Open data folder\nChats, notes, reports and generated files.", lambda: self._open(DATA_DIR)),
                              ("Open log folder", "Open log folder\njarvis.log has details if something goes wrong.", lambda: self._open(LOG_DIR)),
                              ("Device report", "Device report\nSee your full computer configuration.", self.goDevice.emit),
                              ("Export settings", "Export settings\nSave your settings (without API keys) to a file you can keep or move to another PC.", self._export_settings),
                              ("Import settings", "Import settings\nLoad settings from a file made by Export. Your API keys are never touched.", self._import_settings)):
            b = QPushButton(text); b.setProperty("kind", "ghost"); b.setCursor(Qt.PointingHandCursor); b.setToolTip(tip); b.clicked.connect(fn); br.addWidget(b)
        br.addStretch(); w = QWidget(); w.setLayout(br); c.body.addWidget(w)
        self.body.addStretch(1)
        self._style_nav("general")

    # ------------------------------------------------------------ helpers
    def _open(self, path):
        try:
            os.startfile(str(path)) if sys.platform == "win32" else subprocess.Popen(["xdg-open", str(path)])
        except Exception as e:
            self.toast.emit("warn", "Couldn't open", str(e)[:100])

    def _style_nav(self, active):
        for k, (b, ic) in self.navs.items():
            on = k == active
            b.setIcon(icons.icon(ic, theme.C["accent"] if on else theme.C["muted"], 18))
            b.setStyleSheet(f"QPushButton{{text-align:left; border:none; border-radius:10px; padding:9px 12px; font-weight:{600 if on else 400};"
                            f"background:{theme.C['hover'] if on else 'transparent'}; color:{theme.C['accent'] if on else theme.C['text']};}}"
                            f"QPushButton:hover{{background:{theme.C['hover']};}}")

    def _spy(self, _v=0):
        """Highlight the section you are reading in the left list."""
        y = self.scroll.verticalScrollBar().value() + 60
        active = SECTIONS[0][0]
        for key, _label, _ic in SECTIONS:
            c = self.cards.get(key)
            if c is not None and c.isVisible() and c.pos().y() <= y:
                active = key
        self._style_nav(active)

    def _test_duck(self):
        """Shows exactly what the ducker can see (which apps would be lowered, which audio is Jarvis's own), then speaks."""
        import threading

        def work():
            from Backend import Ducking, TextToSpeech
            rows = Ducking.diagnose()
            others = sorted({r["name"].replace(".exe", "") for r in rows if not r["own"]})
            mine = sorted({r["name"].replace(".exe", "") for r in rows if r["own"]})
            if not Ducking.IS_WIN:
                self.toast.emit("warn", "Windows only", "Audio ducking works through the Windows volume mixer.")
            elif not rows:
                self.toast.emit("warn", "No audio sessions found", "Windows reported no apps on the default output. Is pycaw installed (pip install pycaw comtypes)?")
            elif not others:
                self.toast.emit("info", "Nothing else is playing", "Start some music or a video, then test again. Jarvis's own audio: " + (", ".join(mine) or "not active") + " (protected).")
            else:
                self.toast.emit("ok", "Ducking will lower: " + ", ".join(others[:5]), "Jarvis's own audio (" + (", ".join(mine) or "python") + ") is never lowered.")
            TextToSpeech.speak("Testing audio ducking. Other sound should drop while I speak, then come back.")
        threading.Thread(target=work, daemon=True).start()

    SECRET_KEYS = ("GroqAPIKey", "CohereAPIKey", "OpenAIAPIKey", "SerpAPIKey", "HuggingFaceAPIKey", "PollinationsAPIKey", "PORCUPINE_ACCESS_KEY")

    def _export_settings(self):
        import json
        path = DATA_DIR / "settings-export.json"
        data = {k: self._val(k) for k in self.f if k not in self.SECRET_KEYS}
        try:
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            self.toast.emit("ok", "Settings exported", f"{path.name} (no API keys) is in your data folder.")
            self._open(DATA_DIR)
        except Exception as e:
            self.toast.emit("error", "Couldn't export", str(e)[:120])

    def _import_settings(self):
        import json
        from PyQt5.QtWidgets import QFileDialog
        from . import dialogs
        path = dialogs.open_file(self, "Import Jarvis settings", str(DATA_DIR), "Settings (*.json)")
        if not path:
            return
        try:
            data = json.loads(open(path, encoding="utf-8").read())
            ok = {k: str(v) for k, v in data.items() if k in self.f and k not in self.SECRET_KEYS}
            Config.save(ok)
            self.revert()
            self.toast.emit("ok", "Settings imported", f"{len(ok)} settings applied. Review them and press Save to keep them.")
            self._touch()
        except Exception as e:
            self.toast.emit("error", "Couldn't import", str(e)[:120])

    def _goto(self, key):
        card = self.cards.get(key)
        if card:
            self.scroll.verticalScrollBar().setValue(card.pos().y() - 4)
            self._style_nav(key)

    def _filter(self, text):
        q = text.strip().lower()
        vis = {}
        for row, card in self.rows:
            show = (not q) or q in row.search or q in card._title.text().lower()
            row.setVisible(show)
            vis[card] = vis.get(card, False) or show
        for c in self.cards.values():
            c.setVisible(vis.get(c, True) if q else True)

    def _touch(self, *_):
        if not self._loading:
            self._dirty = True
            self.dirty_bar.show()
            self.dirty_bar.setStyleSheet(f"QFrame{{background:{theme.C['panel']}; border:1px solid {theme.C['accent']}; border-radius:16px;}} QLabel{{border:none; background:transparent;}}")

    def _val(self, key):
        w, kind = self.f[key]
        if kind == "switch":
            return "On" if w.isChecked() else "Off"
        if kind in ("combo",):
            return w.currentText().strip()
        if kind in ("seg", "swatch"):
            return w.value()
        if kind == "device":
            t = w.currentText()
            return "" if t == "System default" else t
        if kind == "browser":
            return w.currentData() or ""
        return w.text().strip()

    def _preview(self):
        self.themePreview.emit(self._val("ThemeMode"), self._val("Accent"), self._val("FontSize"))

    def save(self, quiet=False):
        try:
            data = {k: self._val(k) for k in self.f}
            for k in ("GroqAPIKey", "CohereAPIKey", "OpenAIAPIKey", "SerpAPIKey", "HuggingFaceAPIKey", "PORCUPINE_ACCESS_KEY", "ModelName", "CohereModel"):
                if k in data:
                    data[k] = LLM.clean_secret(data[k]) if k.endswith(("Key", "KEY")) or k.endswith("Model") or k == "ModelName" else data[k]
            if data.get("WakeWords") and not [w for w in data["WakeWords"].split(",") if w.strip()]:
                data["WakeWords"] = "jarvis,null"
            before = dict(Config.load())
            Config.save(data)
            try:
                from Backend import Features
                Features.on_settings_changed(before, dict(Config.load()))        # a feature that was just switched on fetches what it needs
            except Exception:
                log.debug("feature provisioning failed", exc_info=True)
            for p in LLM.PROVIDERS.values():
                p.reset()
            Health.reset_cooldown()
            theme.apply(data.get("ThemeMode", "System"), data.get("Accent", "Blue"), data.get("FontSize", "Medium"))
            self._dirty = False
            self.dirty_bar.hide()
            self.engine.reload_config()
            Browsers.refresh()
            if not quiet:
                self.saved.emit()
        except Exception as e:
            self.toast.emit("error", "Couldn't save", str(e)[:140])

    def revert(self):
        self._loading = True
        for k, (w, kind) in self.f.items():
            v = Config.get(k)
            if kind == "switch":
                w.setChecked(Config.flag(k, False))
            elif kind in ("seg", "swatch"):
                w.set(v or (theme.MODES[0] if k == "ThemeMode" else "Blue"))
            elif kind == "combo":
                w.setCurrentText(v)
            elif kind == "text":
                w.setText(v)
        self._loading = False
        self._dirty = False
        self.dirty_bar.hide()
        self._preview()

    # ------------------------------------------------------------ async work
    def _set_busy(self, key, on):
        """Show / hide the loader that belongs to `key` (called on the UI thread via the busy signal)."""
        sp = {"diag": getattr(self, "diag_spin", None), "ollama": getattr(self, "ollama_spin", None), "pull": getattr(self, "pull_spin", None)}.get(key)
        if sp is None and key in self.provider_ui:
            sp = self.provider_ui[key].get("spin")
        if sp is not None:
            sp.start() if on else sp.stop()

    def _async_loads(self):
        self._load_ollama()
        threading.Thread(target=lambda: self.devicesLoaded.emit(Audio.list_input_devices()), daemon=True).start()

    def _fill_devices(self, devs):
        self._loading = True
        cur = Config.get("MicDevice")
        for i, name in devs:
            self.dev_combo.addItem(name)
        self.dev_combo.setCurrentText(cur if cur and self.dev_combo.findText(cur) >= 0 else "System default")
        self._loading = False

    def _fill_browsers(self):
        self._loading = True
        self.browser_combo.clear(); self.browser_combo.addItem("System default", "")
        for b in Browsers.list_browsers():
            self.browser_combo.addItem(b["name"], b["id"])
        i = self.browser_combo.findData(Config.get("PreferredBrowser"))
        self.browser_combo.setCurrentIndex(max(0, i))
        self._loading = False

    def _add_browser(self):
        try:      # Qt's own dialog: the native Windows one talks COM and can trip over another library's COM apartment
            from . import dialogs
            path = dialogs.open_file(self, "Choose a browser or app", "C:/Program Files", "Programs (*.exe);;All files (*)")
        except Exception:
            log.exception("file dialog failed")
            return
        if path:
            b = Browsers.add_custom(path)
            self._fill_browsers()
            if b:
                self.browser_combo.setCurrentIndex(max(0, self.browser_combo.findData(b["id"])))
                self._touch()

    def _load_models(self, provider):
        self.save(quiet=True)

        self.busy.emit(provider, True)

        def work():
            try:
                p = LLM.PROVIDERS[provider]; p.reset()
                self.modelsLoaded.emit(provider, p.discover(True))
            except LLM.LLMError as e:
                self.toast.emit("warn", f"{LLM.NAMES[provider]} models", e.user_message)
            finally:
                self.busy.emit(provider, False)
        threading.Thread(target=work, daemon=True).start()

    def _fill_models(self, provider, models):
        w = self.f["ModelName" if provider == "groq" else "CohereModel"][0]
        self._loading = True
        cur = w.currentText()
        w.clear(); w.addItems(([""] if provider == "cohere" else []) + models)
        w.setCurrentText(cur if cur in models or not models else models[0])
        self._loading = False
        self.toast.emit("success" if models else "warn", f"{LLM.NAMES[provider]} models", f"{len(models)} models available to your key." if models else "No models were returned for this key.")

    def _test(self, only):
        self.save(quiet=True)
        self.diag_lbl.setText("Testing… (up to 20 seconds)")
        keys = [only] if only else ["diag"] + list(self.provider_ui)
        for k in keys:
            self.busy.emit(k, True)
        if only:
            self.busy.emit("diag", True)

        def work():
            try:
                rows = LLM.diagnose(only)
            except Exception as e:
                log.exception("diagnostics failed")
                rows = [{"provider": only or "", "label": "Check", "configured": True, "ok": False, "detail": f"The check itself failed: {e}", "models": [], "ms": 0}]
            self.diagDone.emit(rows)
            for k in set(keys + ["diag"]):
                self.busy.emit(k, False)
        threading.Thread(target=work, daemon=True).start()

    def _show_diag(self, rows):
        lines = []
        for r in rows:
            mark = "✓" if r["ok"] else ("–" if not r["configured"] else "✗")
            lines.append(f"{mark} {r['label']}: {r['detail']}" + (f"  ({len(r['models'])} models, {r['ms']} ms)" if r["models"] else ""))
            ui = self.provider_ui.get(r["provider"])
            if ui and ui["result"]:
                ui["result"].setText(("✓ " if r["ok"] else "✗ ") + r["detail"])
                ui["result"].setStyleSheet(f"color:{theme.C['ok' if r['ok'] else 'err']}; background:transparent;")
                ui["result"].show()
        self.diag_lbl.setText("\n".join(lines) or "Nothing to test.")
        self.update_health(Health.snapshot())

    def update_health(self, snap):
        for name, ui in self.provider_ui.items():
            configured = LLM.PROVIDERS[name].configured()
            h = snap.get(name) or Health.get(name)
            if not configured:
                ui["pill"].set("No key", "muted")
            elif Health.cooling(name):
                ui["pill"].set(f"Paused {Health.cooldown_left(name)}s", "warn")
            elif h["consecutive"] > 0:
                ui["pill"].set("Problem", "err")
            elif h["ok"]:
                ui["pill"].set("Working", "ok")
            else:
                ui["pill"].set("Ready", "accent")
            tip = h["last_error"] if h["last_error"] else "No errors so far."
            ui["pill"].setToolTip(f"{LLM.NAMES[name]} status\n{tip}")
            ui["count"].setText(f"{h['ok']} ok  ·  {h['fail']} failed" + (f"  ·  {h['fallbacks']} backup answers" if h["fallbacks"] else ""))

    def _load_ollama(self):
        self.busy.emit("ollama", True)

        def work():
            try:
                p = LLM.PROVIDERS["ollama"]
                import shutil
                running = p.running(True)
                self.ollamaInfo.emit({"running": running, "installed": bool(shutil.which("ollama")) or running, "models": p.discover(True) if running else []})
            finally:
                self.busy.emit("ollama", False)
        threading.Thread(target=work, daemon=True).start()

    def _show_ollama(self, d):
        if d["running"]:
            self.ollama_pill.set("Running", "ok")
            self.ollama_txt.setText(f"{len(d['models'])} model(s) installed." if d["models"] else "Running, but no model yet - download one below.")
        elif d["installed"]:
            self.ollama_pill.set("Installed, not running", "warn"); self.ollama_txt.setText("Press Start Ollama to run local AI.")
        else:
            self.ollama_pill.set("Not installed", "muted"); self.ollama_txt.setText("Install Ollama (free) to run AI privately on this computer.")
        w = self.f["OllamaModel"][0]
        if d["models"]:
            self._loading = True
            cur = w.currentText(); w.clear(); w.addItems(d["models"]); w.setCurrentText(cur if cur in d["models"] else d["models"][0]); self._loading = False

    def _ollama_start(self):
        self.ollama_pill.set("Starting…", "warn")
        self.busy.emit("ollama", True)

        def work():
            ok, msg = LLM.ollama_start()
            self.toast.emit("success" if ok else "warn", "Ollama", msg); self._load_ollama()
        threading.Thread(target=work, daemon=True).start()

    def _pull(self):
        model = self.pull_edit.text().strip()
        if not model:
            return
        self.pull_btn.setEnabled(False); self.pull_lbl.setText("Starting…"); self.pull_bar.setValue(0)
        self.busy.emit("pull", True)

        def work():
            if not LLM.PROVIDERS["ollama"].running(True):
                ok, msg = LLM.ollama_start()
                if not ok:
                    self.pullDone.emit(False, msg); return
            ok, msg = LLM.ollama_pull(model, lambda pct, txt: self.pullProgress.emit(pct, txt[:40]))
            self.pullDone.emit(ok, msg)
        threading.Thread(target=work, daemon=True).start()

    def _pull_done(self, ok, msg):
        self.pull_btn.setEnabled(True); self.pull_lbl.setText(msg[:60]); self.busy.emit("pull", False)
        self.toast.emit("success" if ok else "error", "Local AI", msg)
        if ok:
            self.pull_bar.setValue(100); self._load_ollama()
            self.f["OllamaModel"][0].setCurrentText(self.pull_edit.text().strip())

    def _test_mic(self):
        self._testing = True; self.heard.setText("Listening… say something")
        self.engine.activate()
        QTimer.singleShot(9000, lambda: setattr(self, "_testing", False))

    def _mic_state(self, state, detail):
        self.mic_switch.blockSignals(True); self.mic_switch.setChecked(state != "off"); self.mic_switch.blockSignals(False)
        self.mic_status.setText({"off": "Microphone is off", "standby": f"On - waiting for “{Config.wake_words()[0]}”" + (f" · {detail.replace('Using ', '')}" if detail.startswith("Using") else ""),
                                 "listening": "Listening…", "error": f"Problem: {detail}"}.get(state, ""))
        if state != "listening":
            self.meter.setValue(0)

    def _test_voice(self):
        self.save(quiet=True)
        threading.Thread(target=lambda: TextToSpeech.speak("Hello, I'm your assistant. This is how I sound."), daemon=True).start()

    def refresh_theme(self):
        self._style_nav("general")
        for w, kind in self.f.values():
            if kind in ("seg", "swatch"):
                w.set(w.value())
        self.update()
