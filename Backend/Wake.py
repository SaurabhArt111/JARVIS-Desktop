# -*- coding: utf-8 -*-
"""Wake-word listener: say "Jarvis" or "Null" (configurable) to summon the assistant.

Engines
  porcupine : offline, very low CPU. Needs PORCUPINE_ACCESS_KEY + `pip install pvporcupine pvrecorder`
              (uses Frontend/Voice/Jarvis.ppn)
  speech    : free fallback using SpeechRecognition. Audio snippets are sent to Google for recognition.
  auto      : porcupine when available, otherwise speech.
"""
import re
import threading
import time

from Backend import Config
from Backend.Config import VOICE_DIR, log

_PHONETIC = {"jarvis": ["jarvis", "jarvas", "jervis", "gervis", "jarvice", "jarvus"],
             "null": ["null", "nul", "nol", "knull", "noll"]}


def _variants():
    out = []
    for w in Config.wake_words():
        out += _PHONETIC.get(w, [w])
    return sorted(set(out), key=len, reverse=True)


def extract_command(heard: str):
    """If `heard` starts with / contains a wake word -> (True, command_after_wake_word)."""
    h = heard.lower().strip()
    alt = "|".join(re.escape(v) for v in _variants())
    m = re.match(rf"^(?:hey|ok|okay|hi|hello|yo)?[\s,]*(?:{alt})\b[\s,.:!-]*(.*)$", h)
    if not m:
        return False, ""
    return True, m.group(1).strip()


class WakeListener:
    def __init__(self, on_wake, is_busy, on_status=lambda s: None):
        self.on_wake, self.is_busy, self.on_status = on_wake, is_busy, on_status
        self._stop = threading.Event()
        self._thread = None
        self.engine = "off"

    def start(self):
        choice = Config.get("WakeEngine", "auto").lower()
        if choice == "off":
            self.on_status("off")
            return
        self._stop.clear()
        target = None
        if choice in ("auto", "porcupine") and Config.get("PORCUPINE_ACCESS_KEY"):
            try:
                import pvporcupine, pvrecorder  # noqa
                target, self.engine = self._run_porcupine, "porcupine"
            except Exception as e:
                log.info("Porcupine unavailable: %s", e)
        if target is None:
            target, self.engine = self._run_speech, "speech"
        self._thread = threading.Thread(target=target, daemon=True, name="wake-listener")
        self._thread.start()

    def stop(self):
        self._stop.set()

    # ------------------------------------------------------------ porcupine
    def _run_porcupine(self):
        import pvporcupine
        from pvrecorder import PvRecorder
        try:
            kw = {"keyword_paths": [str(VOICE_DIR / "Jarvis.ppn")]} if (VOICE_DIR / "Jarvis.ppn").exists() else {"keywords": ["jarvis"]}
            porc = pvporcupine.create(access_key=Config.get("PORCUPINE_ACCESS_KEY"), **kw)
        except Exception as e:
            log.warning("Porcupine init failed (%s). Falling back to speech wake word.", e)
            self.on_status("fallback")
            self.engine = "speech"
            return self._run_speech()
        self.on_status("listening")
        rec = None
        try:
            while not self._stop.is_set():
                if self.is_busy():
                    if rec:
                        rec.stop(); rec.delete(); rec = None
                    time.sleep(0.25)
                    continue
                if rec is None:
                    rec = PvRecorder(frame_length=porc.frame_length)
                    rec.start()
                if porc.process(rec.read()) >= 0:
                    rec.stop(); rec.delete(); rec = None
                    self.on_wake("")
                    time.sleep(0.5)
        except Exception as e:
            log.warning("Porcupine loop error: %s", e)
            self.on_status("error")
        finally:
            try:
                porc.delete()
            except Exception:
                pass

    # --------------------------------------------------------------- speech
    def _run_speech(self):
        try:
            import speech_recognition as sr
        except Exception as e:
            log.info("speech wake word unavailable: %s", e)
            self.on_status("error")
            return
        rec = sr.Recognizer()
        rec.dynamic_energy_threshold = True
        rec.pause_threshold = 0.6
        fails = 0
        self.on_status("listening")
        while not self._stop.is_set():
            if self.is_busy():
                time.sleep(0.25)
                continue
            try:
                with sr.Microphone() as src:
                    rec.adjust_for_ambient_noise(src, duration=0.3)
                    try:
                        audio = rec.listen(src, timeout=2, phrase_time_limit=5)
                    except sr.WaitTimeoutError:
                        continue
                if self.is_busy() or self._stop.is_set():
                    continue
                text = rec.recognize_google(audio, language="en-IN" if Config.get("InputLanguage", "en") == "en" else Config.get("InputLanguage"))
                fails = 0
                hit, cmd = extract_command(text)
                if hit:
                    self.on_wake(cmd)
                    time.sleep(0.5)
            except sr.UnknownValueError:
                pass
            except sr.RequestError:
                fails += 1
                self.on_status("offline")
                time.sleep(min(30, 3 * fails))
            except Exception as e:
                fails += 1
                log.info("wake listener error: %s", e)
                self.on_status("error")
                time.sleep(min(30, 2 * fails))
