# JARVIS / NULL — Voice & Text Desktop Assistant (v2)

A HUD-style desktop assistant with a Siri-like **Dynamic Island**, voice + text control, multi-display
window management and LLM support. Windows 10/11 is the primary target.

## Quick start
```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      (then edit, or use the Settings page)
python main.py              (add --hidden to start in the tray)
```
Or double-click `run_jarvis.bat`. Get a free Groq key at console.groq.com and paste it in **Settings → AI brain**
(or choose a local **Ollama** model). Without a key, all local commands still work.

## Summon it
* Say **"Jarvis …"** or **"Null …"** (e.g. "Hey Jarvis, move Chrome to display 2"). Wake words are configurable.
* **Ctrl+Alt+J** – listen now · **Ctrl+Alt+K** – type to Jarvis (island input) · click the glowing core · tray icon.
* Wake engines: `speech` (free, uses Google recognition), `porcupine` (offline; set `PORCUPINE_ACCESS_KEY`, uses
  `Frontend/Voice/Jarvis.ppn`), `off`.

## Dynamic Island
A black pill at the top-centre of the display your cursor is on (or primary / a chosen display). It morphs between
listening (live waveform), thinking, results with rich cards (weather, timer ring, volume bars, window moved,
displays, system stats), reminder/timer notifications (Dismiss / Snooze) and type-to-ask. Hover pauses auto-dismiss.

## What it can do
Apps & windows (open / switch / minimise / maximise / restore / close-politely), **multi-display**
(move to display N or next, snap left/right/top/bottom/corners/centre/full, list displays & windows, show desktop,
alt-tab, virtual desktops), system (volume, mute, brightness, media keys, screenshot of all displays, lock, sleep,
battery & stats, settings pages), productivity (timers, reminders, notes, calculator), web (weather, news/realtime
answers, Google/YouTube search, play), creation (write content, generate images), typing/keys/scroll helpers,
messaging via WhatsApp/Telegram desktop apps, and free-form chat with an LLM.
Compound commands work: "open Spotify and set a timer for 10 minutes".

## Safety — no deletion, by design
Requests to delete/erase/uninstall/wipe/clear files, folders, apps, history or data are refused at three layers
(user text, AI decision, no executor exists). Generated files never overwrite existing ones; reminders are only
marked done; "close" only sends WM_CLOSE so apps still ask you to save.
Lock and sleep are the only power actions (no shutdown/restart).

## Layout
`main.py` entry · `Backend/` (Engine, Skills, WindowControl, SystemControl, LLM, Safety, Wake, STT/TTS …) ·
`Frontend/GUI/` (HUD window, pages, island, widgets) · `Frontend/Icons/` (Feather "Fi" icons, MIT) ·
`Data/` (chat log, notes, content, images, logs).

## Troubleshooting
* Logs: `Data/Logs/jarvis.log`. Errors also appear as toasts, chat error bubbles (with Retry) and in the island.
* PyAudio install fails → `pip install pipwin && pipwin install pyaudio`, or use a prebuilt wheel.
* Hotkeys need the `keyboard` package; some corporate/anti-cheat setups block global hooks.
* Brightness on external monitors: `pip install screen-brightness-control`.
