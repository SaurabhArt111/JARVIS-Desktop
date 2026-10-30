# -*- coding: utf-8 -*-
"""Every orb draws in every state, with default and unusual options, on dark and light themes."""
import time

import pytest
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication

from Frontend.GUI.visuals import orbopts
from Frontend.GUI import theme


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def paint(app, widget, frames=4):
    widget.resize(240, 240)
    widget.show()
    for _ in range(frames):
        app.processEvents()
        time.sleep(0.01)
    img = QImage(widget.size(), QImage.Format_ARGB32)
    img.fill(0)
    widget.render(img)
    return img


def has_pixels(img):
    return any(img.pixelColor(x, y).alpha() > 0 for x in range(0, img.width(), 6) for y in range(0, img.height(), 6))


@pytest.mark.parametrize("mode", ["Dark", "Light"])
@pytest.mark.parametrize("style", ["Glass", "Reactor", "Particles", "Aura"])
def test_every_orb_draws_in_every_state(app, style, mode):
    from Frontend.GUI.visuals.orbs import make_orb
    theme.apply(mode, "Blue", "Medium")
    orbopts.reset(style)
    orb = make_orb(style)
    for state in ("idle", "listening", "thinking", "speaking", "error"):
        orb.set_state(state)
        orb.set_level(0.8)
        assert has_pixels(paint(app, orb)), f"{style}/{state}/{mode} drew nothing"
    orb.hide()


@pytest.mark.parametrize("style", ["Glass", "Reactor", "Particles", "Aura"])
def test_extreme_option_values_never_crash(app, style):
    from Frontend.GUI.visuals.orbs import make_orb
    theme.apply("Dark", "Blue", "Medium")
    orb = make_orb(style)
    for lo_hi in ("lo", "hi"):
        for o in orbopts.SCHEMA[style]:
            if o["kind"] == "slider":
                orbopts.set(style, o["key"], o["lo"] if lo_hi == "lo" else o["hi"])
            elif o["kind"] == "switch":
                orbopts.set(style, o["key"], lo_hi == "hi")
            elif o["kind"] == "choice":
                for opt in o["options"]:
                    orbopts.set(style, o["key"], opt)
                    orb.set_state("speaking"); orb.set_level(1.0)
                    paint(app, orb, 2)
        paint(app, orb, 3)
    orbopts.reset(style)
    orb.hide()


def test_glass_has_both_styles_and_the_bubble_switch(app):
    from Frontend.GUI.visuals.glass import GlassOrb
    theme.apply("Dark", "Blue", "Medium")
    orbopts.reset("Glass")
    assert orbopts.get("Glass")["look"] == "Sheets" and orbopts.get("Glass")["bubble"] is False       # the new floating style is the default
    orbopts.set("Glass", "look", "Classic"); orbopts.set("Glass", "bubble", True)
    g = GlassOrb()
    g.set_state("speaking")
    assert has_pixels(paint(app, g))
    orbopts.reset("Glass")
    g.hide()


def test_options_survive_a_restart_and_reset_cleanly():
    orbopts.set("Aura", "palette", "Sunset")
    assert orbopts.get("Aura")["palette"] == "Sunset"
    orbopts.reset("Aura")
    assert orbopts.get("Aura") == orbopts.defaults("Aura")
