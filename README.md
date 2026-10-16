# JARVIS / NULL - Voice & Text Desktop Assistant (v3)

Calm light/dark interface, a Siri-style **Dynamic Island**, voice + text control, multi-display window management,
cloud **and local** AI with automatic fallback. Windows 10/11 is the primary target.

## What's new in this update

**One shared brain instead of three that couldn't see each other.** The command router, the chat AI and the features that actually do things
now share the same memory (`Backend/Chatbot.py`) and the same live picture of the world (`Backend/Context.py`): what Jarvis can do, your real
notes / reminders / timers, and the last thing it did. So "what's on my note" is answered from your notes, never invented, and Jarvis can
no longer claim "I've added a reminder" when nothing was written (a guard replaces such claims with an honest message).

**Notes & reminders** (`Backend/Organizer.py`) - add, list, reschedule, edit, add-to, mark done, cancel. Works with "it / that / again / the last one /
the one about milk", asks follow-up questions instead of guessing ("What should I remind you about?" - and your next message is the answer),
and a note that contains a date + time ("meeting tomorrow at 10 am") also becomes a reminder. Nothing is ever deleted: "cancel" only flags a reminder,
edits keep the old wording in `history`, and `Data/Notes/notes.json` replaces the old text file (your `notes.txt` is imported once, then left alone).

**Smart times** (`Backend/TimeParse.py`) - "5 o'clock", "5 pm", "five thirty", "half past five", "in an hour and a half", "tomorrow at 7", "on 14 october",
"friday at 6". With no AM/PM the nearest time still ahead is used (4 PM + "5 o'clock" = 5 PM today; 6 PM + "5 o'clock" = tomorrow). Say "today" for a time that
already passed and Jarvis asks instead of guessing. Alarms ("wake me up at 7") lean AM.

**Open / play where you said** - "open youtube on brave browser", "open github.com in chrome", "open report.pdf in notepad" now use the app you named
(and say so honestly if it isn't installed) instead of a Google search. "Play ..." first pauses whatever is already playing (browser tab, Spotify, VLC ...)
or reuses the YouTube tab that's already open, so you don't get a pile of tabs and two songs at once.

**Greeting** - "Good morning, sir." / "You're up late." by the clock when Jarvis starts (plus today's reminders). Settings > General: on/off and spoken/silent.
Saying "hello", "hey Jarvis" or "good night" gets a time-aware answer too.

**Loaders** - a small spinner shows while Jarvis thinks (chat + Home), while it tests keys, loads models, checks or downloads Ollama models, starts an app,
and while a desktop shortcut is created.

**App icon** (Customize > App icon) - drawn from the orb designs in your accent colour: Follow my orb, Glass, Reactor, Particles, Aura, Classic (your
original), or **your own image**. Round or rounded-square, applied instantly to the window, taskbar, tray and title bar. "Create desktop shortcut"
makes a Jarvis shortcut with the icon (`Data/Icons/app_icon.ico`).

**Second round of fixes**

- **Saying what you're about to do now does it.** "Well planning to play GTA V now", "let's play minecraft", "I'm going to watch YouTube" open the game / app / site instead of
  getting a chatty reply. "Play GTA V" starts the game (not a YouTube search) when it is installed. Games are found in **Steam** (all library drives), the **Epic** launcher,
  Start Menu / Desktop shortcuts and `.url` launchers, with abbreviations ("gta v", "gta 5", "cs2", "cod", "mc") and roman/number spellings handled.
- **The chat AI can no longer pretend.** If a chat answer says "Opening X" / "I've opened/set ..." it did nothing, so Jarvis now re-reads your message as a command and really runs it;
  if there's nothing to run, it says so honestly.
- **Several commands in one sentence all run.** "open chrome and spotify", "open chrome, spotify and notepad", "set volume to 30 and brightness to 50", "mute and take a screenshot".
  Names that contain "and" (Tom and Jerry, Simon and Garfunkel) and notes ("buy milk and eggs") are never cut in half. An installed app now beats a website of the same name
  (Spotify, WhatsApp, Telegram). If one part of a mixed request fails or is for the AI, the other parts still happen and are reported - and nothing runs twice.
- **Wake-up and greeting are written to the chat log** (saying just "Jarvis" is logged with the reply), so the AI remembers what it just said (e.g. "Winding down, or still working?").
- `Data/.gitignore` updated (notes, reminders, icons, generated speech and recovery files stay private; empty `.keep` files keep the folders). **Data/ was cleared** - chat, logs, notes,
  reminders and generated sound are gone, so Jarvis starts fresh.

**Bugs fixed along the way** - chat history was sent to Groq with an extra `ts` field, which Groq rejects (HTTP 400), so chat kept falling back;
reminders could be saved as junk text such as "14 of" or "of ."; a timer could crash after a theme change (`QLabel has been deleted`).

Try: *"remind me to call mom at 5 o'clock"* - *"reschedule it to 6"* - *"make a note dentist tomorrow at 11 am"* - *"what's on my notes"* -
*"open youtube on brave"* - *"play faded"* (while something else is playing).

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
