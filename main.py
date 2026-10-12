# -*- coding: utf-8 -*-
"""JARVIS / NULL - voice & text desktop assistant.

Run:  python main.py          (add --hidden to start in the tray)
"""
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QAction, QApplication, QMenu, QMessageBox, QSystemTrayIcon

from Backend import Config
from Backend.Config import GRAPHICS_DIR, log


def _excepthook(t, v, tb):
    log.error("Unhandled error:\n%s", "".join(traceback.format_exception(t, v, tb)))


sys.excepthook = _excepthook


class Runtime:
    """Owns hotkeys, the wake-word listener, the tray icon and signal wiring."""

    def __init__(self, app):
        from Backend.Engine import Engine
        from Backend.Wake import WakeListener
        from Frontend.GUI import theme
        from Frontend.GUI.island import DynamicIsland
        from Frontend.GUI.main_window import MainWindow

        self.app = app
        theme.apply(Config.get("Theme"), Config.get("FontSize"))
        app.setStyleSheet(theme.stylesheet())
        app.setFont(theme.font())

        self.engine = Engine()
        self.win = MainWindow(self.engine)
        self.island = DynamicIsland(self.engine)
        self._hk = []

        e, w, i = self.engine, self.win, self.island
        w.micRequested.connect(e.activate)
        w.commandRequested.connect(lambda t: e.submit(t, "text"))
        w.quietCommand.connect(lambda t: e.submit(t, "text", echo=False))
        w.settingsApplied.connect(self.reload)
        w.islandToggled.connect(lambda on: i.reload_settings())
        i.submitText.connect(lambda t: e.submit(t, "text"))
        i.micRequested.connect(e.activate)
        i.stopRequested.connect(e.stop_speaking)
        i.openChatRequested.connect(self.show_chat)
        i.snoozeRequested.connect(self.snooze)
        e.hotkeyTriggered.connect(lambda: e.activate())
        e.wakeTriggered.connect(lambda cmd: e.activate(cmd))
        e.stateChanged.connect(self._tray_state)

        self.wake = WakeListener(on_wake=lambda cmd: e.wakeTriggered.emit(cmd), is_busy=e.is_busy,
                                 on_status=lambda s: e.wakeStatus.emit(s))
        self._tray()
        self.reload()
        if not ("--hidden" in sys.argv or Config.flag("StartMinimized", False)):
            self.win.show()
        QTimer.singleShot(1200, self._greet)

    # ----------------------------------------------------------- tray
    def _tray(self):
        icon_path = GRAPHICS_DIR / "Jarvis.png"
        self.tray = QSystemTrayIcon(QIcon(str(icon_path)) if icon_path.exists() else self.app.windowIcon(), self.app)
        m = QMenu()
        for text, fn in (("Open HUD", self.show_main), ("Listen now", lambda: self.engine.activate()),
                         ("Type to Jarvis", self.island.toggle_input), ("Toggle Dynamic Island", self._toggle_island)):
            a = QAction(text, m); a.triggered.connect(lambda _=False, f=fn: f()); m.addAction(a)
        m.addSeparator()
        q = QAction("Quit", m); q.triggered.connect(self.quit); m.addAction(q)
        self._menu = m
        self.tray.setContextMenu(m)
        self.tray.setToolTip(f"{Config.assistant_name()} - ready")
        self.tray.activated.connect(lambda r: self.show_main() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()
        self.app.setQuitOnLastWindowClosed(False)

    def _tray_state(self, s):
        self.tray.setToolTip(f"{Config.assistant_name()} - {s}")

    def show_main(self):
        self.win.showNormal(); self.win.raise_(); self.win.activateWindow()

    def show_chat(self):
        self.show_main(); self.win.go(1)

    def _toggle_island(self):
        on = not Config.flag("IslandEnabled", True)
        Config.save({"IslandEnabled": "On" if on else "Off"})
        self.win.title.island.setChecked(on)
        self.island.reload_settings()

    def snooze(self, text, minutes):
        import datetime as dt
        self.engine.scheduler.add_reminder(dt.datetime.now() + dt.timedelta(minutes=minutes), text)

    # ------------------------------------------------- hotkeys & wake
    def reload(self):
        self.island.reload_settings()
        self.engine.reload_config()
        self.win.home.set_hint()
        self._register_hotkeys()
        self.wake.stop()
        self.wake = type(self.wake)(on_wake=lambda cmd: self.engine.wakeTriggered.emit(cmd), is_busy=self.engine.is_busy,
                                    on_status=lambda s: self.engine.wakeStatus.emit(s))
        QTimer.singleShot(300, self.wake.start)

    def _register_hotkeys(self):
        try:
            import keyboard
        except Exception as ex:
            log.info("keyboard package unavailable (%s); global hotkeys disabled", ex)
            return
        for h in self._hk:
            try:
                keyboard.remove_hotkey(h)
            except Exception:
                pass
        self._hk = []
        for key, fn in ((Config.get("Hotkey", "ctrl+alt+j"), lambda: self.engine.hotkeyTriggered.emit()),
                        (Config.get("HotkeyType", "ctrl+alt+k"), lambda: QTimer.singleShot(0, self.island.toggle_input))):
            try:
                self._hk.append(keyboard.add_hotkey(key, fn))
            except Exception as ex:
                log.info("could not register hotkey %s: %s", key, ex)
                self.engine.notify.emit("warn", "Hotkey unavailable", f"'{key}' could not be registered ({ex.__class__.__name__}).")

    def _greet(self):
        if not self.engine.ai_ready():
            self.engine.notify.emit("warn", "AI key missing", "Open Settings and add a Groq API key to enable chat. Local commands work now.")

    def quit(self):
        self.wake.stop()
        self.engine.shutdown()
        self.tray.hide()
        self.app.quit()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Jarvis")
    icon = GRAPHICS_DIR / "Jarvis.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    try:
        rt = Runtime(app)
    except Exception as e:
        log.exception("startup failed")
        QMessageBox.critical(None, "Jarvis could not start", f"{e}\n\nDetails are in Data/Logs/jarvis.log")
        return 1
    app.aboutToQuit.connect(rt.engine.shutdown)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
