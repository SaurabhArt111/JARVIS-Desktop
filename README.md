# JARVIS / NULL - Voice & Text Desktop Assistant (v4)

Calm light/dark interface, a Siri-style **Dynamic Island**, voice + text control, multi-display window management,
cloud **and local** AI with automatic fallback. Windows 10/11 is the primary target.

## What's new in v4.3 (data that stays, security, temp clean-up, start with Windows, lighter)

* **Taskbar island over a full-screen video or game.** The taskbar is hidden behind a full-screen window, so the island used to float a taskbar's height
  above the bottom edge. It now drops to the very bottom of that display (also when the taskbar is auto-hidden or not there at all) and goes back to
  standing on the taskbar when the full-screen window closes. Switch: `IslandFullscreenBottom`.
* **Your data lives in `%LOCALAPPDATA%\Jarvis`** (settings `.env`, `Data\` with chats, notes, reminders, pictures, logs). A one-file `.exe` unpacks itself
  into `%TEMP%\_MEIxxxx` and that folder is deleted when it closes - nothing of yours is kept there any more. On the first start the old `.env` and `Data/`
  next to the program are **copied** over (never overwritten, nothing deleted at the old place). Afterwards you can delete the old `.env` from the project
  folder - it still holds your keys in plain text. `JARVIS_HOME` (or `JARVIS_ENV` / `JARVIS_DATA`) overrides the place.
* **Security.** API keys and tokens are sealed with Windows' own per-user encryption (DPAPI) inside `.env` (`dpapi:...`): a copy of the file on another
  PC or account is useless, and keys from an older install are sealed on the first start. Keys are scrubbed from the log file and from error texts, the
  settings file is not rewritten when nothing changed, terminals / Windows folder / Jarvis itself stay protected, and the no-delete rule below is unchanged.
  Honest limit: DPAPI protects against other accounts and stolen copies of the file, not against malware already running as you.
* **"Clear my temp files".** Say or type it ("clean the temp folder", "delete all temp files", "clear %temp%") and Jarvis empties `%TEMP%` /
  `AppData\Local\Temp`, **leaving everything that is open or in use** (Windows refuses to delete those, and Jarvis never forces it or closes anything), files
  younger than a minute, its own data folder and every `_MEI...` folder (a running one-file app lives there). Links are never followed. It only works when the
  request is *only* about temp files - "delete temp files and my photos" is still refused. Code: `Backend/TempClean.py`.
* **Start with Windows** (Settings > General, on by default; or say "start with Windows off"). One value in your own `Run` key - no admin rights, no scheduled
  task. It starts `--startup`: waits for the desktop, goes straight to the tray (no window, no spoken greeting) and runs at a lower priority for the first
  minute so logging in stays quick. It repairs itself if you move the folder. Respects Task Manager > Startup apps. Code: `Backend/Startup.py`.
* **Lighter and smoother.** Animation timers stop while their page or window is hidden (no more 25 wake-ups a second for nothing); while no window is open and
  nothing is happening Jarvis runs in Windows' efficiency mode (EcoQoS) and hands unused RAM back; fewer, cheaper garbage collections; the Whisper model no
  longer takes every core; the island outline is not recalculated every frame. Switch: Settings > General > *Save power and RAM*. Code: `Backend/Eco.py`.
  It is full speed again the instant you talk, type or open a window.

* **Building the .exe:** run `build_exe.bat` (instead of auto-py-to-exe). It fixes `Isolated subprocess crashed while importing package 'openwakeword'`
  (exit code 3221225477): PyInstaller imports all packages in one helper process and ONNX Runtime crashes it when loaded after Qt / scipy; the script makes the
  helper load ONNX Runtime first, the same trick `main.py` uses. It does not pack `.env` (your keys would sit inside the .exe) - the .exe reads and writes
  `%LOCALAPPDATA%\Jarvis` and, on the first start, copies a `.env` it finds next to it. Still using auto-py-to-exe? Run `set PYTHONPATH=<project>\tools\pyi_preload`
  in the same terminal before starting it, and drop the `.env`, `Backend` and `tools` entries from "Additional files".

* **"Porcupine not available (No module named 'pvporcupine')"** means an access key is set but the package is missing: `pip install pvporcupine` (now in
  `requirements.txt`). Until then a chosen Porcupine falls back to the free OpenWakeWord before the speech method, and the note is logged once per run.
* **`Data/` next to the program is no longer used** (see above). After the first start copied it, keep it only as a backup; the old `.env` should go.

Things I could not test here (no Windows in the sandbox): the real Win32 calls (fullscreen detection, EcoQoS, DPAPI, registry). They are small, wrapped in
try/except and covered by tests with fakes. Exclusive-fullscreen games (not borderless) hide every overlay on some systems - that is a Windows limit.

## What's new in v4.2 (crash fixes + island polish)

**Fixed**
* **Random native crashes** (`Data/Logs/crash.log`: "comtypes ... unknwn.py in Release", with an innocent-looking frame below it). Windows audio (volume,
  audio sessions, loudness meter, brightness) used COM on short-lived threads that were torn down while interface pointers were still alive; the pointers
  were then released by whichever thread ran Python's garbage collector. All COM now lives on ONE long-lived worker thread (`Backend/ComSafe.py`), pointers
  are released there, two double-release bugs are gone, and the GPU poller / volume slider no longer spawn a thread per tick or mouse move.
* **StreamSync never triggered** - the video detection asked windows for a `focused` field that does not exist (it is `active`), failed quietly and always
  answered "no video". It now finds the right window of a multi-window browser, the display it is on, and whether it is full screen; the Taskbar shape
  supports StreamSync too (the bar hangs from the top of the display, then the island goes back to the taskbar). *Customize > Dynamic Island > only for
  full-screen videos* limits it to full-screen playback.
* **"Creating image…" stuck after the picture arrived** - the label is now painted from the real state of the picture jobs (never from a remembered event),
  re-checked every second, and expires after 15 minutes.
* **Taskbar island floating above the taskbar** - on mixed-DPI / multi-display setups Qt's coordinates were off; the island is now placed in physical pixels
  from the display's work area, sunk 2 px into the taskbar, verified every 2 s (and after a display or taskbar change).
**New**
* **Chat session** - keep chatting within 5 minutes (*Customize > Chat session*) and tapping the island opens the whole scrolling conversation, which then
  stays open until you have been idle that long. After a longer break you get just a small input bar. A new *input bar only* button minimises the
  conversation without losing it.
* **Taskbar island blends with the taskbar** - it reads the colour of your real taskbar (the pixels next to it, else Windows' light / dark and accent
  settings), is a little see-through like it, with the taskbar's own hairline edge and no seam where they meet. *Customize > Blend with the taskbar*.
* **StreamSync for full-screen games** - when Windows reports a full-screen game (also while it is quiet, e.g. in a menu), the island becomes the
  StreamSync bar with the game's name. (Games in true exclusive full screen hide every overlay - use borderless / windowed full screen.)
* **Softer lights** - the StreamSync rim and the island outline are much less bright. The classic flowing glass Listening bar is back (the experimental
  one and its glowing rim were removed).

## v4.1 (fixes from real-PC testing + new designs)

**Fixed**
* **Black island on tap** - the chat panel could end up invisible when it resized while opening. It now always appears (regression test included).
* **"Set volume to 40" without doing it** - the AI sometimes *said* it was done without calling the tool. Requests that obviously need a tool
  (volume, open / close, reminders, "what are my reminders", "which song" ...) now force a real tool call, and the false-claim detector understands
  phrasing like "The volume has been set to 40%".
* **Audio ducking lowered Jarvis instead of other apps** - Jarvis's own audio is now recognised whatever process Windows attributes it to
  (this process, its launcher / terminal, the interpreter). Settings > Audio ducking > *Test ducking* shows exactly which apps it sees;
  `Data/Logs/jarvis.log` says what was lowered.
* **Garbled image replies and wrong shapes** - image requests get a fixed reply (no second AI call), wall-of-dots output is never shown, and
  "9:16", "16 by 9", "portrait", "tall" ... really change the picture's shape (and are not painted into the picture).
* **WhatsApp / Telegram** - the old scripts typed blindly (into a terminal, if that was in front). `Backend/Messenger.py` checks the app window before
  every key, refuses to type elsewhere, handles PyAutoGUI's mouse-corner fail-safe in plain words, and reports the REAL outcome afterwards.
* The main window is clamped to the display it opens on (the "Unable to set geometry" warning).

**New**
* **Notch** redrawn from your SVG, plus a **Taskbar** shape that rises from the top of the taskbar and grows upward (Customize > Dynamic Island > Shape).
* **StreamSync mode** - when a video plays on the island's own display the island becomes the slim trapezoid bar from your design (title scrolls, equalizer
  moves). Click it for controls: previous / -10 s / play / +10 s / next, volume, Ask Jarvis, Hide for this video. A video on another display changes
  nothing; waking Jarvis always shows the listening look, then returns to the bar. Settings: *StreamSync for videos*.
* **Music widget** redesigned: colours from the album art, gradient spectrum, scrolling title, pulsing play button, volume. The idle beat wave now uses thin
  separated bars like your design.
* **Picture previews** keep the picture's real shape (no square crop), are bigger on the island, and open in an in-app **viewer** (click the picture):
  zoom, pan, variations, copy, save a copy. Open / Folder / Copy sit under every picture.
* **Dialogs** (import / export, colour picker, picture viewer) use native Windows file dialogs, a themed colour picker and dark title bars.
* **Siri-style wake word** - install `openwakeword` and say **"Hey Jarvis"**: a tiny always-on engine listens, and speech recognition runs only after it
  fires (before, every sound was sent to Google speech-to-text just to look for "Jarvis"). Settings > Voice: engine (auto / openwakeword / porcupine /
  speech / off) and sensitivity. Porcupine still works with a key.

## What's new in v4

**One brain.** Everything you say - typed or spoken - now goes to the chat AI *first*. It fixes speech-recognition slips, decides what you
meant and calls **tools** (`Backend/Tools.py`: open / close, windows, reminders, notes, timers, music, search, weather, system, messages, calls,
documents, images, keyboard, calculator, Jarvis itself). One sentence can hold several requests - *"what's on my display, put Chrome and Edge
side by side, and what do you know about X"* runs the window tools and answers the question in one reply, with one memory. Tools only act and
report; the AI words the answer and never claims something happened unless a tool confirms it (`Backend/Agent.py`). If no AI is reachable, the
offline command parser still runs simple commands. Settings > AI > *One brain, many tools* (turn it off to get the older layered routing).

**Fixed from your chat log.** "is their any reminder for 3:30pm today?" is answered from your real reminders (tool `reminder` -> list with a time
filter; the offline parser handles the typo too). "Which song is playing?" uses Windows' media session (`Backend/NowPlaying.py`: title, artist, app,
position - Spotify, YouTube, Apple Music, VLC, any browser tab); without the optional `winrt` packages it falls back to window titles. A double
submit of the same text within 1.5 s is ignored.

**System protection.** Jarvis never closes terminals (cmd, PowerShell, Windows Terminal, conhost, wsl ...), itself or what started it, Windows
shell/system processes, or anything that lives inside `C:\Windows` / System32 (harmless built-ins like Notepad and Calculator can still be closed).
It never types or presses keys into a terminal, and never opens, searches or edits anything inside the Windows folder. (`Backend/Safety.py`)

**Audio ducking.** While Jarvis speaks, every other app's sound fades to a chosen level and returns smoothly to *exactly* where it was
(`Backend/Ducking.py`, Settings > Audio ducking). Apps that start playing mid-sentence are ducked too, Jarvis's own voice is never lowered, replies
in a row don't make the music pump, and if Jarvis is killed mid-sentence the volumes are restored at the next start.

**Dynamic Island, redesigned** (`Frontend/GUI/island.py`)
* **Idle:** a floating *pill* or a *notch* attached to the top edge (your design), with a lit dot - or, while music plays, a live **beat wave**
  that follows the real output loudness. Hover it during music to open the player. Middle-click pauses / resumes. Right-click for a menu.
* **Tap = chat.** One input line; send and the latest messages appear, the island grows with each new message up to a fixed maximum height (then it
  scrolls), with a **speaker switch (Jarvis speaks / stays silent)**, *open the full chat*, *input bar only* and *close*. A bare input bar folds back
  after 3-4 s of inactivity; a conversation stays for the whole chat session (5 min by default). Never while you type, hover, or Jarvis is working or
  speaking. Reopen any time - within the session with the whole conversation, later with a fresh bar.
* **Listening look:** *Bar* (island bar with orb + ribbon) or *Orb* (just the orb you chose on the Home page, no background, size up to 150 px).
* **Widgets** from your design - Music, Reminder calendar, Hardware monitor, Weather - appear when you ask for them (or from the right-click menu).
* **Beyond a notification pill:** sized by its content (no clipping), follows the display you pick, stays above full-screen apps, shows a mini
  dot-matrix animation while a picture is being made.

**Pictures** (`Backend/ImageGeneration.py`): the best available model through Hugging Face Inference Providers - Qwen-Image 2512, then FLUX.1-dev,
Z-Image-Turbo, FLUX.1-schnell (or one model you choose) - with the free Pollinations service as an automatic fallback. Your dot-matrix video is
re-created natively (`Frontend/GUI/dotmatrix.py`, resolution independent, follows your accent): it plays in the chat and on the island, and the
dots swell and dissolve into the finished picture. Files go to `Data/Images`, never overwritten. (The original video is kept in `docs/reference`.)

**Customize** - *Glass* now has two looks from your files: **Sheets** (the new floating light sheets; default) and **Classic** (the crystal bead),
a bubble on/off switch, ribbon shapes (Flow / Bars / Line), colour, glow, thickness, speed and presets. *Reactor, Particles* (background black /
transparent / theme, dot count, size, colour ...) and a **redesigned Aura** (liquid glass marble with a voice ring, sparks and palettes) have
their own options too. All options apply live everywhere. The island has its own designer with a live preview.

**Chat page** shows *every* message ever exchanged in a **virtualized list** (only what is on screen exists as widgets: 5,000 messages open in ~0.1 s),
with day separators, search and a count. **Commands page** rebuilt: search, categories, pinned and recent commands, "needs AI / Windows / internet"
tags, a try-your-own box. **Settings page** gained One brain, Audio ducking and Images sections, scroll-aware navigation, and export / import of
settings (API keys are never exported).

## Earlier updates
### v3 notes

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
**Dynamic Island:** a small pill is always at the top of your screen (Settings > Island: *Always show the mini island*). Click it to chat; double-click it to open the main window.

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
The **Customize** page (side nav) > *Home orb*, with live previews you can switch between Idle / Listening / Thinking / Speaking, saved instantly: **Glass** (default: floating light sheets that follow your voice and stretch into a ribbon; a classic crystal-bead look is one switch away), **Reactor**, **Particles** or **Aura** - each with its own options below the tiles. The island uses the same orb (or the glass wave in its bar) while listening, thinking and speaking.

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
Delete/erase/uninstall/wipe/clear requests are refused at three layers (your text, the AI's decision, no executor exists). The one exception is the
temp-file clean-up described in v4.3 (your own temp folder only, nothing in use, nothing forced). New files never overwrite
old ones; closing an app only asks it to close; Lock and Sleep are the only power actions. Terminals, Jarvis itself and the Windows folder are
protected (see *System protection* above). Resetting an orb / island option only changes that setting - never your content.

## Troubleshooting
Logs: `%LOCALAPPDATA%\\Jarvis\\Data\\Logs\\jarvis.log`; native crashes: `...\\Data\\Logs\\crash.log`. PyAudio on Windows: `pip install pipwin && pipwin install pyaudio`.

## Optional packages
* `winrt-*` (in requirements.txt): richer "now playing" (cover art, position, seek, real prev / next). Without them the title comes from window titles.
* `huggingface_hub`: the best image route (all Hugging Face providers); without it plain HTTPS to the hf-inference router is used, then Pollinations.
* Audio ducking and the beat wave need `pycaw` + `comtypes` (Windows).

## Tests
`python -m pytest tests` - 90+ tests run against a throw-away data folder (never your real settings): the agent loop with a scripted fake AI,
tools, reminders, safety rules, ducking with fake audio sessions, image providers with mocked HTTP, every orb in every state on both themes, the
island's behaviour (tap-to-chat, growth cap, collapse timing, history, voice switch, shapes) and the virtual chat list (scroll anchoring, search).
Windows-only calls (media session, mixer, window management) can't run on other systems, so they are exercised through fakes; the code paths are
guarded and log instead of crashing if a Windows API refuses.

## Where things live
`Backend/Agent.py` the loop - `Backend/Tools.py` the tools - `Backend/LLM.py` providers + tool calling - `Backend/Ducking.py` - `Backend/NowPlaying.py` -
`Backend/ImageGeneration.py` - `Backend/Safety.py` - `Frontend/GUI/island.py` + `islandchat.py` + `islandwidgets.py` - `orbs.py` + `glass.py` + `orbopts.py` -
`designer.py` (Customize cards) - `virtualchat.py` - `dotmatrix.py` - `Backend/Secrets.py` (sealed keys) - `Backend/TempClean.py` - `Backend/Startup.py` -
`Backend/Eco.py` + `Frontend/GUI/ecogov.py` + `idle.py` (power / RAM).
