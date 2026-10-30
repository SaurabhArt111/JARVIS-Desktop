# -*- coding: utf-8 -*-
"""The assistant engine: one place where text/voice requests become actions.

Pipeline (AgentMode On, the default - ONE brain):
           safety guard -> the chat AI reads the request (fixing speech-recognition slips), calls tools (open, windows, reminders, notes, timers,
           media, search, images ...) and words the answer itself (Backend.Agent / Backend.Tools).  If no AI can be reached, the offline command
           parser (Backend.Skills) still runs simple commands.
Pipeline (AgentMode Off, the older layered routing): safety guard -> pending question -> local skills -> AI decision model -> executors -> reply
Every turn - chat answers AND command results - is written to the shared memory (Backend.Chatbot), and every AI call gets the same
live picture of notes / reminders / timers (Backend.Context), so the models no longer contradict what Jarvis actually did.
The UI (main window, Dynamic Island, tray) only talks to this object through Qt signals/slots.
Mic state comes from exactly one source: Backend.Audio.AudioHub (see micStateChanged).
"""
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PyQt5.QtCore import QObject, pyqtSignal

from Backend import (Agent, Audio, Automation, Chatbot, Config, Context, Ducking, Greeting, Health, ImageGeneration, LLM, NowPlaying, Organizer, Safety,
                     Skills, TextToSpeech, Util)
from Backend.Dialog import Dialog
from Backend.Config import log
from Backend.Result import Result
from Backend.Scheduler import Scheduler
from Backend.Wake import extract_command

IDLE, LISTENING, THINKING, SPEAKING, ERROR = "idle", "listening", "thinking", "speaking", "error"


class Engine(QObject):
    stateChanged = pyqtSignal(str)              # assistant activity: idle | listening | thinking | speaking | error
    micStateChanged = pyqtSignal(str, str)      # microphone: off | standby | listening | error  (+ detail)
    levelChanged = pyqtSignal(float)
    userSaid = pyqtSignal(str, str)             # text, source (voice|text|wake)
    assistantSaid = pyqtSignal(object)          # Result
    notify = pyqtSignal(str, str, str)          # level(info|success|warn|error), title, message
    event = pyqtSignal(dict)                    # timer_done / reminder
    wakeStatus = pyqtSignal(str)
    activity = pyqtSignal(str, str, bool)       # icon, text, ok
    thinkingText = pyqtSignal(str)
    aiHealth = pyqtSignal(dict)                 # Health snapshot
    gotoPage = pyqtSignal(str)
    hotkeyTriggered = pyqtSignal()
    nowPlaying = pyqtSignal(object)             # Backend.NowPlaying.Track whenever the song / state changes
    mutedChanged = pyqtSignal(bool)             # Jarvis's voice muted / allowed (shared by the title bar, the island and the tray)
    imageEvent = pyqtSignal(dict)               # image_start | image_stage | image_partial | image_done | image_error

    def __init__(self):
        super().__init__()
        self.state = IDLE
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="jarvis")
        self.scheduler = Scheduler(self._on_sched)
        self.dialog = Dialog()                      # pending questions + "what we were just talking about"
        self.speak_replies = Config.flag("SpeakReplies", False)
        self.muted = Config.flag("VoiceMuted", False)
        self._active = 0
        self._last_submit = ("", 0.0)
        self._active_lock = threading.Lock()
        self._last_note = {}
        g = self._guard
        self.hub = Audio.AudioHub(on_state=g(self._on_mic_state), on_level=g(lambda v: self.levelChanged.emit(v)),
                                  on_command=g(self._on_heard), on_nospeech=g(self._on_nospeech),
                                  on_error=g(lambda m: self._note("mic", "error", "Microphone", m, 20)),
                                  on_wake_status=g(lambda s: self.wakeStatus.emit(s)))
        try:
            from Backend import Features
            Features.hooks["audio"] = self.hub.reload            # a downloaded speech / wake engine is picked up without a restart
        except Exception:
            pass
        LLM.listeners.append(self._on_llm_event)
        Health.on_change(lambda name, snap: self.aiHealth.emit(Health.snapshot()))
        TextToSpeech.warmup()
        self._pool.submit(Ducking.recover)                   # if the last run died while music was ducked, give every app its volume back
        ImageGeneration.listeners.append(self._on_image_event)
        self.track = NowPlaying.Track()
        self._watcher = NowPlaying.Watcher(self._on_track)
        self._watcher.start()

    # ------------------------------------------------------------ plumbing
    @staticmethod
    def _guard(fn):
        """Audio threads may call back while the app is closing; a deleted Qt object must never raise there."""
        def inner(*a, **k):
            try:
                return fn(*a, **k)
            except RuntimeError:
                return None
        return inner

    def start_audio(self):
        self.hub.start()

    def _note(self, key, level, title, msg, every=60):
        """Rate-limited notification (never spam the user with the same problem)."""
        now = time.time()
        if now - self._last_note.get(key, 0) >= every:
            self._last_note[key] = now
            self.notify.emit(level, title, msg)

    def _set(self, state):
        if state != self.state:
            self.state = state
            self.stateChanged.emit(state)

    def is_busy(self):
        return self.state in (THINKING, SPEAKING)

    def reload_config(self):
        self.speak_replies = Config.flag("SpeakReplies", False)
        self.hub.reload()

    def ai_ready(self):
        return LLM.configured()

    def set_muted(self, muted: bool):
        """Mute / allow Jarvis's voice everywhere (replies, reminders, greetings). Remembered between runs."""
        muted = bool(muted)
        changed = muted != self.muted
        self.muted = muted
        if muted:
            TextToSpeech.stop()
        Config.save({"VoiceMuted": "On" if muted else "Off"})
        if changed:
            self.mutedChanged.emit(muted)

    def island_voice(self) -> bool:
        """Does Jarvis speak the answers to messages typed in the island chat?"""
        return (not self.muted) and Config.flag("IslandSpeak", False)

    def set_island_voice(self, on: bool):
        """The speaker button in the island chat: allow speaking (also un-mutes) or stay silent."""
        Config.save({"IslandSpeak": "On" if on else "Off"})
        if on:
            self.set_muted(False)
        else:
            TextToSpeech.stop()
        self.mutedChanged.emit(self.muted)

    def announce(self, text: str, ok: bool = True, speak: bool = True, icon: str = "message-circle"):
        """Report something that finished AFTER the reply (a sent message, a failed automation): shown on the island and in the chat, and spoken
        when asked to. Safe to call from any thread."""
        result = Result(text, ok=ok, icon=icon if ok else "alert-triangle", kind="action" if ok else "error")
        result.speak = speak
        self.activity.emit(result.icon, text[:90], ok)
        self._deliver(result, "voice" if speak else "text")

    def _on_track(self, tr):
        self.track = tr
        self.nowPlaying.emit(tr)

    def _on_image_event(self, ev):
        self.imageEvent.emit(ev)
        if ev["type"] == "image_done":
            self.activity.emit("image", f"Image ready: {ev.get('prompt', '')[:60]}", True)
        elif ev["type"] == "image_error":
            self.activity.emit("image", ev.get("error", "Image failed")[:90], False)

    def set_mic(self, on: bool):
        self.hub.set_enabled(on)

    def _on_sched(self, ev):
        self.event.emit(ev)
        is_timer = ev["type"] == "timer_done"
        self.activity.emit("clock" if is_timer else "bell", f"{ev['label']} finished" if is_timer else f"Reminder: {ev['text']}", True)
        if Config.flag("SpeakReminders", True) and not self.muted:
            text = (f"Your {ev['label'].lower()} is finished." if is_timer else f"Reminder: {ev['text']}.")
            self._pool.submit(self._speak_event, text)

    def _speak_event(self, text, what="reminder", channel="reminders"):
        """Say a reminder / timer / greeting out loud. Waits for any answer that is already being spoken (never cuts it off)."""
        try:
            end = time.time() + 40
            while TextToSpeech.is_speaking() and time.time() < end:
                time.sleep(0.25)
            with self._active_lock:
                self._active += 1
            self.hub.pause(True)                    # don't let the microphone hear Jarvis's own voice
            try:
                if self.state == IDLE:
                    self._set(SPEAKING)
                spoke = TextToSpeech.speak(text, channel=channel)
                if not spoke:
                    self._note("tts", "warn", "Voice output", f"I couldn't speak that {what}. Check your speakers and internet, or test the voice in Settings > Voice.", 300)
            finally:
                if self.state == SPEAKING:
                    self._set(IDLE)
                with self._active_lock:
                    self._active -= 1
                threading.Timer(0.5, self._resume).start()
        except Exception:
            log.exception("speaking an event failed")

    # ------------------------------------------------------------ greeting
    def greet(self, speak: bool = True):
        """Hello by the clock ('Good morning, sir.' / 'You're up late...'), plus what is coming up today. Offline, instant."""
        text = Greeting.startup_message(self.scheduler)
        Chatbot.remember("assistant", text)                        # so the chat log (and the AI) know what Jarvis just said
        self.assistantSaid.emit(Result(text, icon=Greeting.icon(), kind="chat", speak=False, extra={"greeting": True}))
        self.activity.emit(Greeting.icon(), text[:90], True)
        if speak and not self.muted:
            self._pool.submit(self._speak_event, text, "greeting", "replies")

    # ----------------------------------------------------------------- mic
    def _on_mic_state(self, state, detail):
        self.micStateChanged.emit(state, detail)
        if state == Audio.LISTENING:
            if Config.flag("DuckWhileListening", False):
                Ducking.begin("listen")
            self._set(LISTENING)
        else:
            Ducking.end("listen")
            if self.state == LISTENING:
                self._set(IDLE)

    def _on_heard(self, text, source):
        self.submit(text, source)

    def _on_nospeech(self):
        if self.state == LISTENING:
            self._set(IDLE)
        self.assistantSaid.emit(Result("I didn't catch that. Try again, or type your request.", ok=False, icon="mic-off", kind="info", speak=False))

    def _on_llm_event(self, ev):
        if ev["type"] == "fallback":
            names = ", ".join(LLM.NAMES.get(f, f) for f in ev["failed"])
            self._note("fb:" + ev["to"], "info", "Using backup AI", f"{names} didn't work ({ev['why'][:90]}). Answered by {LLM.NAMES[ev['to']]}.", 120)

    # ------------------------------------------------------ public actions
    def submit(self, text, source="text", echo=True):
        text = (text or "").strip()
        if not text:
            return
        now = time.time()
        if text.lower() == self._last_submit[0] and now - self._last_submit[1] < 1.5:
            log.info("ignored a duplicate submit: %r", text)       # a double click / key repeat / wake + text must not run a command twice
            return
        self._last_submit = (text.lower(), now)
        hit, rest = extract_command(text)
        if hit and not rest:                       # the user only said/typed the name: start listening
            self._wake_ack(text, source)
            self.activate()
            return
        if echo:
            self.userSaid.emit(text, source)
        self._pool.submit(self._safe_handle, text, source)

    def _wake_ack(self, text, source):
        """Saying just the name wakes Jarvis. It is shown in the chat and written to the chat log like any other turn."""
        ack = random.choice(["Yes, {a}?", "I'm listening, {a}.", "Go ahead, {a}.", "At your service, {a}."]).format(a=Greeting.address())
        self.userSaid.emit(text, source)
        self.assistantSaid.emit(Result(ack, icon="mic", kind="chat", speak=False, extra={"quiet": True}))
        Chatbot.remember_turn(text, ack)

    def activate(self, command=""):
        """Mic button / hotkey / click on the orb. Toggles listening."""
        if command:
            self.submit(command, "wake")
            return
        if TextToSpeech.is_speaking():
            TextToSpeech.stop()
        if self.hub.state == Audio.LISTENING:      # second press stops listening
            self.hub.cancel()
            return
        self.hub.pause(False)
        self.hub.arm_command()

    def stop_speaking(self):
        TextToSpeech.stop()

    def cancel(self):
        TextToSpeech.stop()
        self.hub.cancel()

    # ------------------------------------------------------------ pipeline
    def _safe_handle(self, text, source):
        try:
            self._handle(text, source)
        except Exception:
            log.exception("worker crashed on %r", text)
            self._set(IDLE)
            self.assistantSaid.emit(Result.error("Something went wrong. The details are in the log: Data\\Logs\\jarvis.log inside the Jarvis data folder (%LOCALAPPDATA%\\Jarvis)."))

    def _handle(self, text, source):
        with self._active_lock:
            self._active += 1
        self.hub.pause(True)
        try:
            self._set(THINKING)
            self.thinkingText.emit(text)
            LLM._tls.meta = {}
            t0 = time.time()
            try:
                result = self._process(text)
            except LLM.LLMError as e:
                icon = {"network": "wifi-off", "auth": "key", "no_key": "key", "access": "lock"}.get(e.kind, "alert-triangle")
                result = Result.error(e.user_message, icon=icon)
                result.extra["ai_error"] = e.kind
                self._note("ai-err", "warn" if e.kind in ("rate", "network") else "error", "AI unavailable", e.user_message, 30)
            except Exception as e:
                log.exception("command failed: %s", text)
                result = Result.error("Something went wrong while doing that. The details are in the log file.")
                self._note("cmd", "error", "Command failed", str(e)[:140], 10)
            meta = LLM.last()
            if meta.get("provider"):
                result.extra["provider"], result.extra["fallback"] = meta["provider"], meta.get("fallback", False)
            log.info("handled %r in %.2fs -> %s", text, time.time() - t0, result.text[:80])
            self.activity.emit(result.icon, result.text[:90], result.ok)
            if result.extra.get("goto"):
                self.gotoPage.emit(result.extra["goto"])
            if result.kind != "error" and not result.extra.get("ai_error"):
                Chatbot.remember_turn(text, result.text)           # one shared memory for the router AND the chat AI
                if result.kind == "action" and result.ok:
                    self.dialog.note_action(result.text[:140].rstrip("."))
            self._deliver(result, source)
            bg = result.extra.get("background")                      # work that finishes later and reports its real outcome (messages ...)
            if callable(bg):
                threading.Thread(target=bg, args=(self.announce,), daemon=True, name="background-task").start()
            if result.extra.get("expect_reply") and source in ("voice", "wake"):
                threading.Timer(1.0, self._listen_for_answer).start()       # a question was asked: listen for the answer without the wake word
        finally:
            with self._active_lock:
                self._active -= 1
                last = self._active == 0
            if last:
                threading.Timer(0.5, lambda: self._resume()).start()

    def _resume(self):
        with self._active_lock:
            if self._active == 0:
                self.hub.pause(False)

    def _listen_for_answer(self):
        with self._active_lock:
            if self._active > 0 or TextToSpeech.is_speaking():
                return
        self.hub.pause(False)
        self.hub.arm_command(10.0)

    def _clean_temp(self) -> Result:
        from Backend import TempClean
        self.thinkingText.emit("Cleaning temporary files…")
        return TempClean.run()

    def _process(self, text) -> Result:
        if Safety.is_temp_cleanup_request(text):                    # the one kind of clean-up that is allowed (user's temp folder only, nothing in use)
            return self._clean_temp()
        if Safety.is_delete_request(text):
            return Result(Safety.refusal(text), ok=False, icon="shield-off", kind="blocked")
        if self.dialog.waiting():                                   # only the offline parser ever asks a pending question
            answered = self.dialog.resume(Util.strip_wake(text), self)
            if answered is not None:
                return answered
        if Config.flag("AgentMode", True):
            return self._agent(text)
        return self._route(text)

    def _agent(self, text) -> Result:
        """ONE brain: the chat AI hears the request first and calls tools. Offline / no tool support -> the older local parser."""
        clean = Util.strip_wake(text) or text
        try:
            result = Agent.run(clean, self, on_step=lambda label, name: self.thinkingText.emit(label), world=self._world())
        except LLM.LLMError as e:
            if not Config.flag("AgentFallback", True):
                raise
            log.info("agent unavailable (%s): %s - trying the offline command parser", e.kind, e.user_message)
            local = Skills.run_local(clean, self)
            if local is None:
                if e.kind == "model":                                # the AI works but can't call tools: use the layered router + chat
                    return self._route(text)
                raise
            local.extra.pop("rest", None)
            local.extra["offline"] = True
            return local
        Agent.open_pending_links(result)
        if result.text.rstrip().endswith("?") and result.kind != "error":
            result.extra["expect_reply"] = True                      # the AI asked something: listen for the answer without the wake word
        return result

    def _route(self, text) -> Result:
        """Local skills first (instant, offline), then the AI router. For a request with several commands the local layer does the
        parts it understands and hands ONLY the rest on - so no part is ignored and none is run twice."""
        local = Skills.run_local(text, self)
        if local is not None:
            rest = local.extra.pop("rest", None)
            if not rest:
                return local
            parts = [local]
            for p in rest:
                try:
                    parts.append(self._route(p))
                except LLM.LLMError as e:
                    parts.append(Result.error(f"I couldn't work out '{p}': {e.user_message}"))
            return Automation.combine(parts)
        from Backend.Model import FirstLayerDMM
        decisions = FirstLayerDMM(text, Chatbot.recent(8), self._world())
        log.info("decision: %s", decisions)
        if any(Safety.is_blocked_command(d) for d in decisions):
            return Result(Safety.refusal(text), ok=False, icon="shield-off", kind="blocked")
        return self._execute(decisions, text)

    def _world(self):
        return Context.block(self.scheduler, self.dialog)

    def _execute(self, decisions, original, allow_chat=True) -> Result:
        results, general, realtime = [], [], []
        for d in decisions:
            low = d.lower()
            rest = d.partition(" ")[2].strip()
            try:
                if low.startswith("general"):
                    general.append(rest)
                elif low.startswith("realtime"):
                    realtime.append(rest)
                elif low.startswith("exit"):
                    results.append(Result("Goodbye, Sir. I'll be here when you need me.", icon="moon", kind="chat"))
                elif low.startswith("control"):
                    results.append(Skills.run_local(rest, self) or Result.error(f"I couldn't work out how to do '{rest}'."))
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
                    results.append(Skills.run_local(rest, self) or Result.error(f"I can't do '{rest}' yet."))
                elif low.startswith(("reminder", "note")):
                    cmd = Util.strip_wake(original) if Organizer.related(original) else rest
                    r = Organizer.handle(cmd, self) or Organizer.handle(rest, self)
                    results.append(r or Result("I couldn't work out that one. Try 'remind me to call mom at 5 pm', 'make a note buy milk', "
                                               "'what's on my notes' or 'reschedule it to 6 pm'.", ok=False, icon="help-circle", kind="chat"))
                elif low.startswith(("whatsapp to", "send message", "telegram to")):
                    kind = "telegram" if low.startswith("telegram") else "whatsapp"
                    results.append(Automation.send_message(kind, re.sub(r"^(?:whatsapp to|send message(?: to)?|telegram to)\s*", "", d, flags=re.I)))
            except LLM.LLMError:
                raise
            except Exception as e:
                log.exception("executor failed for %s", d)
                results.append(Result.error(f"I couldn't complete '{d}': {str(e)[:100]}"))
        if (general or realtime) and allow_chat:
            q = " and ".join(general + realtime) or original
            try:
                if realtime:
                    from Backend.RealtimeSearchEngine import RealtimeSearchEngine
                    ans = RealtimeSearchEngine(q)
                    card = None
                    src = getattr(RealtimeSearchEngine, "sources", [])
                    if src:
                        card = {"type": "browse", "title": "Sources", "subtitle": "Tap a source to open it", "icon": "link", "url": "",
                                "links": [{"title": t, "url": u} for t, u in src[:3]]}
                    results.append(Result(ans, icon="globe", kind="chat", card=card))
                else:
                    org = Organizer.handle(Util.strip_wake(original), self) if Organizer.related(original) else None
                    # safety net: notes / reminders never go to the chat AI blindly
                    results.append(org if org is not None else self._chat(q, original))
            except LLM.LLMError as e:
                if not results:
                    raise
                results.append(Result.error(f"I did the rest, but couldn't answer the other part: {e.user_message}"))   # keep what already happened
        if not results:
            org = Organizer.handle(Util.strip_wake(original), self) if Organizer.related(original) else None
            return org or (self._chat(original, original) if allow_chat else Result("I couldn't work out what to do with that.", ok=False, icon="help-circle", kind="chat"))
        if len(results) == 1:
            return results[0]
        chat = [r for r in results if r.kind == "chat"]
        acts = [r for r in results if r.kind != "chat"]
        main = (chat or acts)[-1]
        card = next((r.card for r in reversed(acts) if r.card and r.card.get("type") == "browse"), None) or main.card or (acts[-1].card if acts else None)
        return Result(" ".join([r.text for r in acts] + [r.text for r in chat]), ok=all(r.ok for r in results), icon=main.icon,
                      card=card, kind="chat" if chat else "action")

    def _chat(self, q, original) -> Result:
        """Ask the chat AI with the live picture of the world in view. The chat AI only TALKS: if its answer claims it did something
        ("Opening GTA V. Enjoy.") that is false, so instead the message is re-read as a command and really executed - and if there is
        nothing to execute, the user is told honestly that nothing happened."""
        ans = Chatbot.ChatBot(q, self._world())
        if Context.claims_action(ans):
            log.info("chat answer claimed an action it can't have done: %r", ans[:100])
            acted = self._act_instead(original)
            if acted is not None:
                return acted
            return Result(Context.HONEST_FALLBACK, ok=False, icon="help-circle", kind="chat")
        return Result(ans, icon="message-circle", kind="chat")

    def _act_instead(self, original):
        from Backend.Model import FirstLayerDMM
        try:
            intents = FirstLayerDMM(original, Chatbot.recent(8), self._world(), force_action=True)
        except LLM.LLMError:
            return None
        if not intents or any(Safety.is_blocked_command(d) for d in intents):
            return None
        log.info("re-read as a command: %s", intents)
        return self._execute(intents, original, allow_chat=False)

    # ------------------------------------------------------------ delivery
    def _deliver(self, result: Result, source: str):
        self.assistantSaid.emit(result)
        want = result.speak and not self.muted and (source in ("voice", "wake") or self.speak_replies or (source == "island" and Config.flag("IslandSpeak", False)))
        if want and result.kind != "info":
            self._set(SPEAKING)
            try:
                if not TextToSpeech.speak(result.text):
                    self._note("tts", "warn", "Voice output", "I couldn't speak that reply. Check your speakers and internet, "
                               "or test the voice in Settings > Voice.", 300)
            except Exception:
                log.exception("speech failed")
        self._set(IDLE)

    def shutdown(self):
        try:
            self._watcher.stop()
            self.hub.stop()
            self.scheduler.shutdown()
            TextToSpeech.stop()
            Ducking.shutdown()
            from Backend import Runner
            Runner.stop_all()                                  # the local AI / speech helper programs end with Jarvis
            self._pool.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
