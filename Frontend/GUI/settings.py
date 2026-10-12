# -*- coding: utf-8 -*-
"""SETTINGS page: saves to .env and applies live."""
import threading

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QScrollArea, QVBoxLayout, QWidget)

from Backend import Config, LLM
from . import theme
from .widgets import HudPanel

VOICES = ["en-GB-RyanNeural", "en-US-GuyNeural", "en-US-JennyNeural", "en-IN-PrabhatNeural", "en-IN-NeerjaNeural",
          "en-CA-LiamNeural", "en-AU-WilliamNeural", "en-GB-SoniaNeural"]
MODELS = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "openai/gpt-oss-120b", "qwen/qwen3-32b"]


class SettingsPage(QWidget):
    saved = pyqtSignal()
    testDone = pyqtSignal(bool, str)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        root = QVBoxLayout(self); root.setContentsMargins(22, 18, 22, 18); root.setSpacing(12)
        t = QLabel("SETTINGS"); t.setProperty("role", "caps"); root.addWidget(t)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        host = QWidget(); host.setStyleSheet("background:transparent;")
        grid = QGridLayout(host); grid.setSpacing(16); grid.setContentsMargins(0, 0, 8, 0)
        self.f = {}

        def panel(title, icon, col, row):
            p = HudPanel(title, icon); form = QFormLayout(); form.setLabelAlignment(Qt.AlignLeft); form.setSpacing(10)
            form.setHorizontalSpacing(16); p.body.addLayout(form); grid.addWidget(p, row, col); return form

        def line(form, key, label, secret=False, ph=""):
            e = QLineEdit(Config.get(key)); e.setPlaceholderText(ph)
            if secret:
                e.setEchoMode(QLineEdit.Password)
            form.addRow(self._l(label), e); self.f[key] = e

        def combo(form, key, label, options, editable=False):
            c = QComboBox(); c.setEditable(editable); c.addItems(options)
            cur = Config.get(key)
            if cur and c.findText(cur) < 0:
                c.addItem(cur)
            c.setCurrentText(cur or options[0]); form.addRow(self._l(label), c); self.f[key] = c

        def toggle(form, key, label, default):
            c = QCheckBox(); c.setChecked(Config.flag(key, default)); form.addRow(self._l(label), c); self.f[key] = c

        a = panel("Profile & wake word", "user", 0, 0)
        line(a, "Username", "Your name"); line(a, "Assistantname", "Assistant name")
        line(a, "WakeWords", "Wake words", ph="jarvis,null")
        combo(a, "WakeEngine", "Wake engine", ["auto", "speech", "porcupine", "off"])
        line(a, "PORCUPINE_ACCESS_KEY", "Porcupine key", True, "optional - offline wake word")
        line(a, "Hotkey", "Voice hotkey", ph="ctrl+alt+j"); line(a, "HotkeyType", "Type hotkey", ph="ctrl+alt+k")

        b = panel("AI brain", "cpu", 1, 0)
        combo(b, "LLMProvider", "Provider", ["groq", "ollama", "openai"])
        line(b, "GroqAPIKey", "Groq API key", True, "free at console.groq.com")
        combo(b, "ModelName", "Groq model", MODELS, True)
        line(b, "OllamaURL", "Ollama URL"); line(b, "OllamaModel", "Ollama model")
        line(b, "OpenAIAPIKey", "OpenAI-compatible key", True); line(b, "OpenAIModel", "OpenAI model")
        line(b, "SerpAPIKey", "SerpAPI key (search)", True, "optional - DuckDuckGo is used otherwise")
        line(b, "HuggingFaceAPIKey", "HuggingFace key (images)", True)
        row = QHBoxLayout(); self.test_btn = QPushButton("Test AI connection"); self.test_btn.setProperty("kind", "ghost")
        self.test_btn.clicked.connect(self._test); self.test_lbl = QLabel(""); self.test_lbl.setWordWrap(True)
        row.addWidget(self.test_btn); row.addWidget(self.test_lbl, 1); b.addRow(row)

        c = panel("Voice", "volume-2", 0, 1)
        combo(c, "AssistantVoice", "Voice", VOICES, True)
        line(c, "InputLanguage", "Speech language", ph="en, hi, gu ...")
        toggle(c, "SpeakReplies", "Speak typed replies", False)

        d = panel("Dynamic Island", "maximize", 1, 1)
        toggle(d, "IslandEnabled", "Enable Dynamic Island", True)
        toggle(d, "IslandIdlePill", "Show idle pill", False)
        combo(d, "IslandDisplay", "Show on display", ["cursor", "primary", "1", "2", "3", "4"])

        e = panel("Appearance & startup", "sliders", 0, 2)
        combo(e, "Theme", "Theme", list(theme.PALETTES))
        combo(e, "FontSize", "Text size", list(theme.SIZES))
        line(e, "WeatherCity", "Default weather city", ph="auto-detect")
        toggle(e, "StartMinimized", "Start in tray", False)

        scroll.setWidget(host); root.addWidget(scroll, 1)
        bar = QHBoxLayout(); bar.addStretch()
        save = QPushButton("Save & apply"); save.setProperty("kind", "primary"); save.setCursor(Qt.PointingHandCursor); save.clicked.connect(self.save)
        bar.addWidget(save); root.addLayout(bar)
        self.testDone.connect(self._test_result)

    def _l(self, text):
        l = QLabel(text); l.setProperty("role", "muted"); return l

    def _val(self, k):
        w = self.f[k]
        if isinstance(w, QCheckBox):
            return "On" if w.isChecked() else "Off"
        if isinstance(w, QComboBox):
            return w.currentText().strip()
        return w.text().strip()

    def save(self):
        try:
            Config.save({k: self._val(k) for k in self.f})
            theme.apply(Config.get("Theme"), Config.get("FontSize"))
            self.engine.reload_config()
            self.saved.emit()
        except Exception as e:
            self.test_lbl.setText(f"Could not save settings: {e}")

    def _test(self):
        self.save()
        self.test_btn.setEnabled(False); self.test_lbl.setText("Testing…")

        def work():
            try:
                LLM.chat([{"role": "user", "content": "Reply with the single word: ready"}], max_tokens=8, timeout=12)
                self.testDone.emit(True, "Connected. The AI brain is online.")
            except LLM.LLMError as e:
                self.testDone.emit(False, e.user_message)
            except Exception as e:
                self.testDone.emit(False, str(e)[:120])
        threading.Thread(target=work, daemon=True).start()

    def _test_result(self, ok, msg):
        self.test_btn.setEnabled(True)
        self.test_lbl.setStyleSheet(f"color:{theme.C['ok' if ok else 'err']};")
        self.test_lbl.setText(msg)
