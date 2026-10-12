# -*- coding: utf-8 -*-
"""The assistant engine: one place where text/voice requests become actions.

Pipeline:  safety guard -> local skills (instant, offline) -> AI decision model -> executors -> reply (+ speech)
The UI (main window, Dynamic Island, tray) only talks to this object through Qt signals/slots.
"""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PyQt5.QtCore import QObject, pyqtSignal

from Backend import Automation, Chatbot, Config, LLM, Safety, Skills, SpeechToText, TextToSpeech
from Backend.Config import log
from Backend.Result import Result
from Backend.Scheduler import Scheduler, parse_when

IDLE, LISTENING, THINKING, SPEAKING, ERROR = "idle", "listening", "thinking", "speaking", "error"


class Engine(QObject):
    # state machine & audio
    stateChanged = pyqtSignal(str)
    levelChanged = pyqtSignal(float)
    # conversation
    userSaid = pyqtSignal(str, str)             # text, source (voice|text|wake)
    assistantSaid = pyqtSignal(object)          # Result
    # ambient notifications / errors
    notify = pyqtSignal(str, str, str)          # level(info|success|warn|error), title, message
    event = pyqtSignal(dict)                    # timer_done / reminder
    wakeStatus = pyqtSignal(str)
    activity = pyqtSignal(str, str, bool)       # icon, text, ok
    thinkingText = pyqtSignal(str)
    hotkeyTriggered = pyqtSignal()
    wakeTriggered = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.state = IDLE
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="jarvis")
        self._cancel = threading.Event()
        self._busy = threading.Event()
        self.scheduler = Scheduler(self._on_sched)
        self.speak_replies = Config.flag("SpeakReplies", False)
        self.muted = False
        self._last_level = 0.0

    # --------------------------------------------------------------- state
    def _set(self, state):
        if state != self.state:
            self.state = state
            self.stateChanged.emit(state)

    def is_busy(self):
        return self._busy.is_set() or self.state in (LISTENING, THINKING, SPEAKING)

    def reload_config(self):
        self.speak_replies = Config.flag("SpeakReplies", False)

    def set_muted(self, muted: bool):
        self.muted = muted
        if muted:
            TextToSpeech.stop()

    def ai_ready(self):
        return LLM.configured()

    def _on_sched(self, ev):
        self.event.emit(ev)
        if ev["type"] == "timer_done":
            self.activity.emit("clock", f"{ev['label']} finished", True)
        else:
            self.activity.emit("bell", f"Reminder: {ev['text']}", True)

    # ------------------------------------------------------ public actions
    def submit(self, text, source="text", echo=True):
        text = (text or "").strip()
        if not text:
            return
        if echo:
            self.userSaid.emit(text, source)
        self._pool.submit(self._handle, text, source)

    def activate(self, command=""):
        """Wake word / hotkey / mic button. With `command` it runs straight away."""
        if TextToSpeech.is_speaking():
            TextToSpeech.stop()
        if self.state == LISTENING:        # second press stops listening
            self._cancel.set()
            return
        if command:
            self.submit(command, "wake")
        else:
            self._pool.submit(self._listen)

    def stop_speaking(self):
        TextToSpeech.stop()

    def cancel(self):
        self._cancel.set()
        TextToSpeech.stop()

    # --------------------------------------------------------------- voice
    def _level(self, v):
        # throttle & smooth to keep the UI light
        self._last_level = self._last_level * 0.5 + v * 0.5
        self.levelChanged.emit(self._last_level)

    def _listen(self):
        if self._busy.is_set():
            return
        self._busy.set()
        self._cancel.clear()
        try:
            self._set(LISTENING)
            text = SpeechToText.listen_once(self._level, self._cancel)
            self.levelChanged.emit(0.0)
            if self._cancel.is_set():
                self._set(IDLE)
                return
            if not text:
                self._set(IDLE)
                self.assistantSaid.emit(Result("I didn't catch that. Try again, or type your request.", ok=False,
                                               icon="mic-off", kind="info", speak=False))
                return
        except SpeechToText.MicError as e:
            self.levelChanged.emit(0.0)
            self._set(ERROR)
            self.notify.emit("error", "Microphone", str(e))
            self.assistantSaid.emit(Result.error(str(e), icon="mic-off"))
            self._set(IDLE)
            return
        except Exception as e:
            log.exception("listen failed")
            self.levelChanged.emit(0.0)
            self.notify.emit("error", "Voice input failed", str(e))
            self._set(IDLE)
            return
        finally:
            self._busy.clear()
        self.userSaid.emit(text, "voice")
        self._handle(text, "voice")

    # ------------------------------------------------------------ pipeline
    def _handle(self, text, source):
        self._busy.set()
        try:
            self._set(THINKING)
            self.thinkingText.emit(text)
            t0 = time.time()
            try:
                result = self._process(text)
            except LLM.LLMError as e:
                result = Result.error(e.user_message, icon="wifi-off" if e.kind == "network" else "key" if e.kind in ("auth", "no_key") else "alert-triangle")
                self.notify.emit("warn" if e.kind in ("rate", "network") else "error", "AI unavailable", e.user_message)
            except Exception as e:  # never let a bug kill the loop
                log.exception("command failed: %s", text)
                result = Result.error("Something went wrong while doing that. The details are in the log file.")
                self.notify.emit("error", "Command failed", str(e)[:140])
            log.info("handled %r in %.2fs -> %s", text, time.time() - t0, result.text[:80])
            self.activity.emit(result.icon, result.text[:90], result.ok)
            self._deliver(result, source)
        finally:
            self._busy.clear()

    def _process(self, text) -> Result:
        # 1. SAFETY - nothing that deletes ever goes further
        if Safety.is_delete_request(text):
            return Result(Safety.refusal(text), ok=False, icon="shield-off", kind="blocked")
        # 2. local instant skills
        local = Skills.run_local(text, self)
        if local is not None:
            return local
        # 3. AI decision layer
        from Backend.Model import FirstLayerDMM
        decisions = FirstLayerDMM(text)
        log.info("decision: %s", decisions)
        if any(Safety.is_blocked_command(d) for d in decisions):
            return Result(Safety.refusal(text), ok=False, icon="shield-off", kind="blocked")
        return self._execute(decisions, text)

    def _execute(self, decisions, original) -> Result:
        results, general, realtime = [], [], []
        for d in decisions:
            low = d.lower()
            head, _, rest = d.partition(" ")
            rest = rest.strip()
            try:
                if low.startswith("general"):
                    general.append(rest)
                elif low.startswith("realtime"):
                    realtime.append(rest)
                elif low.startswith("exit"):
                    results.append(Result("Goodbye, Sir. I'll be here when you need me.", icon="moon", kind="chat"))
                elif low.startswith("control"):
                    r = Skills.run_local(rest, self)
                    results.append(r or Result.error(f"I couldn't work out how to do '{rest}'."))
                elif low.startswith("open"):
                    results.append(Automation.open_app(rest))
                elif low.startswith("close"):
                    results.append(Automation.close_app(rest))
                elif low.startswith("play"):
                    results.append(Automation.play(rest))
                elif low.startswith("generate image"):
                    results.append(Automation.generate_image(rest))
                elif low.startswith("google search"):
                    results.append(Automation.google_search(rest[len("search"):].strip()))
                elif low.startswith("youtube search"):
                    results.append(Automation.youtube_search(rest[len("search"):].strip()))
                elif low.startswith("content"):
                    results.append(Automation.write_content(rest))
                elif low.startswith("system"):
                    r = Skills.run_local(rest, self)
                    results.append(r or Result.error(f"I can't do '{rest}' yet."))
                elif low.startswith("reminder"):
                    when, msg = parse_when(rest)
                    if when:
                        self.scheduler.add_reminder(when, msg or "your reminder")
                        nice = when.strftime("%I:%M %p on %d %B").lstrip("0")
                        results.append(Result(f"Reminder set for {nice}: {msg}.", icon="bell"))
                    else:
                        results.append(Result.error("I couldn't understand the reminder time."))
                elif low.startswith(("whatsapp to", "send message", "telegram to")):
                    kind = "telegram" if low.startswith("telegram") else "whatsapp"
                    rest2 = re.sub(r"^(?:whatsapp to|send message(?: to)?|telegram to)\s*", "", d, flags=re.I)
                    results.append(Automation.send_message(kind, rest2))
            except LLM.LLMError:
                raise
            except Exception as e:
                log.exception("executor failed for %s", d)
                results.append(Result.error(f"I couldn't complete '{d}': {str(e)[:100]}"))
        if general or realtime:
            q = " and ".join(general + realtime) or original
            if realtime:
                self._set(THINKING)
                from Backend.RealtimeSearchEngine import RealtimeSearchEngine
                ans = RealtimeSearchEngine(q)
                icon = "globe"
            else:
                ans = Chatbot.ChatBot(q)
                icon = "message-circle"
            results.append(Result(ans, icon=icon, kind="chat"))
        if not results:
            return Result(Chatbot.ChatBot(original), icon="message-circle", kind="chat")
        if len(results) == 1:
            return results[0]
        chat = [r for r in results if r.kind == "chat"]
        acts = [r for r in results if r.kind != "chat"]
        text = " ".join([r.text for r in acts] + [r.text for r in chat])
        main = (chat or acts)[-1]
        return Result(text, ok=all(r.ok for r in results), icon=main.icon, card=main.card or (acts[-1].card if acts else None),
                      kind="chat" if chat else "action")

    # ------------------------------------------------------------ delivery
    def _deliver(self, result: Result, source: str):
        self.assistantSaid.emit(result)
        # voice requests always get a spoken answer; typed ones only if "speak typed replies" is on
        want_voice = result.speak and not self.muted and (source in ("voice", "wake") or self.speak_replies)
        if want_voice and result.kind != "info":
            self._set(SPEAKING)
            TextToSpeech.speak(result.text)
        self._set(IDLE)

    def shutdown(self):
        try:
            self.scheduler.shutdown()
            TextToSpeech.stop()
            self._pool.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
