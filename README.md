# JARVIS / NULL - Voice & Text Desktop Assistant (v3)

Calm light/dark interface, a Siri-style **Dynamic Island**, voice + text control, multi-display window management,
cloud **and local** AI with automatic fallback. Windows 10/11 is the primary target.

## Quick start
```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python main.py              (add --hidden to start in the tray)
```
Or double-click `run_jarvis.bat` (installs, starts, and restarts after a hard crash).
Then open **Settings > AI**, paste a Groq and/or Cohere key and press **Test**.

## Summon it
Say **"Jarvis ..."** or **"Null ..."**, press **Ctrl+Alt+J** (listen) / **Ctrl+Alt+K** (type), click the orb, or use the tray icon.
**Dynamic Island:** a small pill is always at the top of your screen (Settings > Island: *Always show the mini island*). Click it to type (it shrinks back after ~5 s if you type nothing) - **double-click it, or the empty text box, to open the main window.**

## AI: providers, fallback, local
* Roles: **Cohere** is preferred for understanding commands, **Groq** for chat (change in Settings). Either falls back to the other,
  then to **Ollama** (local), then OpenAI-compatible if set.
* **Model discovery:** the app asks each provider which models YOUR key can use - no more hard-coded names that return 404.
* **Fallback error counter:** per-provider ok/failed counts, last error and an automatic cooldown (a failing provider is skipped for a few
  minutes instead of slowing every request). See Settings > AI, the title-bar AI pill, or say "AI status". Chat bubbles show "via Cohere - backup".
* **Groq 404 `model_not_found`** for every model means the key's *project* has no model access: console.groq.com > Settings > Limits
  (enable models) or create a key in another project. Settings > AI > Test tells you exactly this.
* **Local AI:** Settings > AI > Local AI: start Ollama, see your hardware-based recommendation, download a model, set "Where AI runs" to Local only.
  Say "use local AI" / "use cloud AI" any time.

## Microphone (one source of truth)
A single audio hub owns the mic. States everywhere in the UI: **Off** (device released) / **On** / **Listening** / **Problem**.
Master switch: title-bar "Mic" pill, Settings > Voice, tray menu, or say "stop listening". It also fixes cut-off commands ("close the ...") by
waiting for the rest of the sentence, and never hears Jarvis's own voice.

## Home visual
The **Customize** page (side nav) > *Home orb*, with live previews you can switch between Idle / Listening / Thinking / Speaking, saved instantly: **Glass** (default: a crystal orb with a flowing band of light that follows your voice and morphs into a ribbon), **Reactor** (rings and ticks), **Particles** (3D dot sphere) or **Aura** (soft gradient). The Dynamic Island uses the same glass wave while listening, thinking and speaking, and *Island look* switches it between always-black and theme-following.

Volume and brightness are real sliders (Home > Sound & display, and in the island): click or drag, mouse wheel and arrow keys fine-tune, and they follow the hardware volume keys.
On short screens (e.g. 1366x768) the Home page switches to a compact layout and its side columns scroll instead of overlapping.

## Where generated sound lives
`Data/Sound/replies/` and `Data/Sound/reminders/`: three rotating files each (`part_1.mp3` ... `part_3.mp3`), overwritten in turn - three are needed so the next
sentence can be prepared while the current one plays. Reminders are spoken through their own folder. (Older versions left `speech_a/b/c.mp3` in `Data/`; they are unused and safe for you to remove.)

## Highlights
Displays & windows with real app icons, drag-and-drop between displays, snap/move/focus/close controls, "identify displays" - Device page with the
full hardware report - screenshots (all displays / one display / one window / region) with preview - installed-app index (says honestly when an app
isn't installed) - browser tasks open in the island with a countdown and a browser/app picker - reminders and timers are **spoken** - tooltips on every control.

## Safety - no deletion, by design
Delete/erase/uninstall/wipe/clear requests are refused at three layers (your text, the AI's decision, no executor exists). New files never overwrite
old ones; closing an app only asks it to close; Lock and Sleep are the only power actions.

## Troubleshooting
Logs: `Data/Logs/jarvis.log`; native crashes: `Data/Logs/crash.log`. PyAudio on Windows: `pip install pipwin && pipwin install pyaudio`.
