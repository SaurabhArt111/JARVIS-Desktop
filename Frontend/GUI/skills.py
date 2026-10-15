# -*- coding: utf-8 -*-
"""COMMANDS page: a clickable library of everything the assistant can do + the safety statement."""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import icons, theme
from .widgets import Card as HudPanel, Divider

CATALOG = [
    ("Apps & windows", "layout", ["Open Chrome", "Switch to Spotify", "Minimize Notepad", "Maximize this window", "Close Notepad", "What's open?"]),
    ("Multiple displays", "monitor", ["Move Chrome to display 2", "Snap VS Code left", "Move this window to the next display",
                                      "Put Spotify on the right half", "List my displays", "Next desktop"]),
    ("System control", "sliders", ["Volume up", "Set volume to 40", "Brightness down", "Mute", "Lock my PC", "How's my system?", "Tell me about my PC", "Open quick settings"]),
    ("Screenshots & files", "camera", ["Take a screenshot", "Screenshot of display 2", "Screenshot of this window", "Take a snip", "Open downloads folder", "What's on my clipboard?"]),
    ("Timers & maths", "clock", ["Set a timer for 10 minutes", "Stop the timer", "What's 15% of 240?", "What time is it?", "What's the date today?"]),
    ("Reminders", "bell", ["Remind me to call mom at 5 o'clock", "Remind me in 30 minutes to stretch", "What are my reminders?", "Reschedule it to 6 pm",
                           "Push it by 10 minutes", "Mark the reminder as done", "Set an alarm for 6:30 am"]),
    ("Notes", "file-text", ["Make a note buy milk", "Make a note team meeting tomorrow at 10 am", "What's on my notes?", "Add butter to the last note",
                            "Edit my last note to buy eggs", "Make that note a reminder for 3 pm"]),
    ("Web & media", "globe", ["Open YouTube", "Open YouTube on Brave", "Play lofi beats", "Play faded on Brave", "Search for python tutorials",
                              "Open report.pdf in Notepad", "What's the weather?", "Next track"]),
    ("Create & chat", "edit-3", ["Write an email asking my manager for leave", "Generate image of a lion in space", "Tell me a joke",
                                 "Explain quantum computing simply", "Type hello world", "Scroll down"]),
]


class SkillsPage(QWidget):
    commandRequested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self); root.setContentsMargins(26, 22, 26, 22); root.setSpacing(14)
        t = QLabel("Commands"); t.setProperty("role", "h1"); root.addWidget(t)
        sub = QLabel("Click any command to run it - or say it out loud. Everything below also works by typing.")
        sub.setProperty("role", "muted"); root.addWidget(sub)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        host = QWidget(); host.setStyleSheet("background:transparent;")
        grid = QGridLayout(host); grid.setSpacing(16); grid.setContentsMargins(0, 0, 8, 0)
        for i, (title, ic, cmds) in enumerate(CATALOG):
            panel = HudPanel(title, ic)
            flow = QVBoxLayout(); flow.setSpacing(6)
            for c in cmds:
                b = QPushButton("  " + c); b.setProperty("kind", "chip"); b.setCursor(Qt.PointingHandCursor)
                b.setIcon(icons.icon("chevron-right", theme.C["accent"], 14)); b.setStyleSheet("text-align:left;")
                b.setToolTip(f"Run this\nSends “{c}” as a command."); b.clicked.connect(lambda _=False, x=c: self.commandRequested.emit(x))
                flow.addWidget(b)
            panel.body.addLayout(flow)
            grid.addWidget(panel, i // 3, i % 3)
        safe = HudPanel("Safety", "shield-off")
        msg = QLabel("Deleting is switched off.\n\nJarvis cannot delete, erase, uninstall or clear files, folders, apps, history or data - "
                     "by voice, text or through the AI. Generated files never overwrite existing ones, and closing an app only asks it "
                     "to close, so you're still prompted to save.")
        msg.setWordWrap(True); msg.setFont(theme.font(10.5)); safe.body.addWidget(msg)
        grid.addWidget(safe, (len(CATALOG) + 2) // 3, 0, 1, 3)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)
