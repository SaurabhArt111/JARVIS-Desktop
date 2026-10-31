# -*- coding: utf-8 -*-
"""Wi-Fi / Bluetooth / hotspot / airplane mode: never switched without the PIN, and the PIN never shows up anywhere."""
import time

import pytest

from Backend.ai import Tools
from Backend.core import Config, Pin
from Backend.core.Dialog import Dialog
from Backend.system import Radios


class Ctx:
    def __init__(self):
        self.dialog = Dialog()


@pytest.fixture()
def radios(monkeypatch):
    switched = []
    monkeypatch.setattr(Radios, "switch", lambda radio, on: switched.append((radio, on)) or (True, f"{Radios.NAMES[radio]} is {'on' if on else 'off'}."))
    monkeypatch.setattr(Radios, "state", lambda: {"wifi": "on", "bluetooth": "off", "mobile": "none", "hotspot": "off", "airplane": False})
    Config.save({"SecurityPin": ""})
    Pin._state.update(fails=0, until=0.0)
    yield switched
    Config.save({"SecurityPin": ""})
    Pin._state.update(fails=0, until=0.0)


def test_pin_is_stored_only_as_a_hash():
    assert Pin.set_pin("4821") == (True, "PIN saved.")
    stored = Config.get("SecurityPin")
    assert "4821" not in stored and stored.startswith("pbkdf2$")
    assert Pin.verify("4821") and Pin.verify("four eight two one") and not Pin.verify("1111")
    assert Pin.set_pin("9999", "0000")[0] is False                     # changing needs the current PIN
    assert Pin.set_pin("", "4821")[0] and not Pin.is_set()
    assert Pin.set_pin("12")[0] is False and Pin.set_pin("123456789")[0] is False
    Config.save({"SecurityPin": ""})


def test_without_a_pin_nothing_is_switched(radios):
    o = Tools.execute("radio", {"action": "off", "radio": "wifi"}, Ctx())
    assert not o.ok and "no PIN is set" in o.text and radios == []


def test_switching_asks_for_the_pin_and_only_the_right_one_works(radios):
    Pin.set_pin("4821")
    ctx = Ctx()
    o = Tools.execute("radio", {"action": "off", "radio": "wi-fi"}, ctx)
    assert o.result.text == "What's your PIN to turn off Wi-Fi?" and radios == []
    assert ctx.dialog.waiting_secret()
    r = ctx.dialog.resume("1234", ctx)
    assert not r.ok and "isn't right" in r.text and radios == []
    Tools.execute("radio", {"action": "off", "radio": "wifi"}, ctx)
    r = ctx.dialog.resume("4 8 2 1", ctx)
    assert r.ok and r.text == "Wi-Fi is off." and radios == [("wifi", False)]
    assert r.extra["activity"]["title"] == "Wi-Fi"                     # the island shows it as a live activity


def test_a_new_command_instead_of_a_pin_switches_nothing_and_costs_no_try(radios):
    Pin.set_pin("4821")
    ctx = Ctx()
    Tools.execute("radio", {"action": "on", "radio": "bluetooth"}, ctx)
    r = ctx.dialog.resume("open chrome", ctx)
    assert "No PIN given" in r.text and radios == [] and Pin._state["fails"] == 0


def test_three_wrong_pins_lock_it(radios):
    Pin.set_pin("4821")
    ctx = Ctx()
    for _ in range(3):
        Tools.execute("radio", {"action": "on", "radio": "hotspot"}, ctx)
        ctx.dialog.resume("0000", ctx)
    assert Pin.locked_for() > 0
    o = Tools.execute("radio", {"action": "on", "radio": "hotspot"}, ctx)
    assert "Too many wrong PINs" in o.text and not Pin.verify("4821") and radios == []


def test_status_needs_no_pin_and_toggle_picks_the_opposite(radios):
    o = Tools.execute("radio", {"action": "status"}, Ctx())
    assert o.ok and "Wi-Fi on" in o.text and "Bluetooth off" in o.text
    Pin.set_pin("4821")
    ctx = Ctx()
    assert Tools.execute("radio", {"action": "toggle", "radio": "bluetooth"}, ctx).result.text == "What's your PIN to turn on Bluetooth?"


@pytest.mark.parametrize("name,key", [("Wi-Fi", "wifi"), ("blue tooth", "bluetooth"), ("mobile hotspot", "hotspot"), ("flight mode", "airplane"),
                                      ("Airplane mode", "airplane"), ("toaster", "")])
def test_names(name, key):
    assert Radios.normalise(name) == key


def test_engine_never_shows_logs_or_remembers_a_pin(radios, monkeypatch, caplog):
    from PyQt5.QtCore import QCoreApplication
    from Backend.voice import TextToSpeech
    from Backend.ai import Chatbot, Interpreter, Agent
    from Backend.core.Engine import Engine
    from Backend.core.Result import Result
    app = QCoreApplication.instance() or QCoreApplication([])
    monkeypatch.setattr(TextToSpeech, "warmup", lambda *a, **k: None)
    monkeypatch.setattr(TextToSpeech, "speak", lambda *a, **k: True)
    monkeypatch.setattr(Interpreter, "available", lambda: False)
    Pin.set_pin("4821")
    e = Engine()
    said, remembered = [], []
    monkeypatch.setattr(Chatbot, "remember_turn", lambda u, a: remembered.append((u, a)))
    e.userSaid.connect(lambda t, s: said.append(t))
    got = []
    e.assistantSaid.connect(got.append)
    o = Tools.execute("radio", {"action": "off", "radio": "wifi"}, e)                # (as if the AI had called the tool)
    assert e.dialog.waiting_secret()
    with caplog.at_level("INFO"):
        e.submit("4821", "text")
        end = time.time() + 3
        while not got and time.time() < end:
            app.processEvents(); time.sleep(0.01)
    e.shutdown()
    assert got and got[0].text == "Wi-Fi is off."
    assert all("4821" not in t for t in said) and all("4821" not in u for u, _ in remembered)
    assert "4821" not in caplog.text
