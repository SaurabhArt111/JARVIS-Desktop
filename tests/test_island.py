# -*- coding: utf-8 -*-
"""Dynamic Island behaviour (offscreen): tap-to-chat, growth with a height cap, inactivity collapse, history, voice switch, Orb / Bar looks."""
import time

import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from Backend import Config
from Backend.Result import Result
from fake_engine import FakeEngine


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from Frontend.GUI import theme
    theme.apply("Dark", "Blue", "Medium")
    return a


@pytest.fixture()
def isl(app):
    Config.save({"IslandEnabled": "On", "IslandMini": "On", "IslandShape": "Pill", "IslandIdle": "Auto", "IslandListenStyle": "Bar",
                 "IslandChatCollapse": "4", "IslandSpeak": "Off", "IslandWidgetsOnAsk": "On"})
    from Frontend.GUI.island import DynamicIsland
    eng = FakeEngine()
    w = DynamicIsland(eng)
    w.show_idle()
    QTest.qWait(150)
    yield w, eng
    w.collapse()
    w._hide_now()


def wait(ms):
    QTest.qWait(ms)


def test_tap_opens_a_single_line_input_bar(isl):
    w, eng = isl
    w.show_chat(focus=False)
    wait(500)
    assert w.mode == "chat" and w._chat is not None
    assert not w._chat.has_messages() and w.pill.height() < 80          # "a simple chat input bar", like before


def test_island_grows_with_each_message_then_stops_at_a_fixed_height(isl):
    w, eng = isl
    w.show_chat(focus=False); wait(450)
    heights = [w.pill.height()]
    for i in range(8):
        w._chat_submit(f"message number {i} " + "word " * (i * 4))
        eng.assistantSaid.emit(Result("A fairly long answer " * (3 + i), icon="message-circle"))
        wait(330)
        heights.append(w.pill.height())
    from Frontend.GUI.islandchat import HEADER_H, INPUT_H, MAX_LIST
    cap = HEADER_H + INPUT_H + MAX_LIST + 40
    assert heights[1] > heights[0] + 20                                    # grew after the first message
    assert max(heights) <= cap + 2                                         # never beyond the fixed maximum
    assert heights[-1] == pytest.approx(heights[-2], abs=3)                # and then it scrolls instead
    assert w._chat.scroll.verticalScrollBar().maximum() > 0


def test_it_folds_back_after_inactivity_but_not_while_typing_or_busy(isl):
    w, eng = isl
    Config.save({"IslandChatCollapse": "1"})
    w.show_chat(focus=False); wait(450)
    w._chat.edit.setText("half a thought")                                  # typed text must never be thrown away
    wait(1900)
    assert w.mode == "chat"
    w._chat.edit.clear(); wait(200)
    w._chat.set_busy(True, "Working…"); eng.state = "thinking"              # Jarvis is busy
    wait(1700)
    assert w.mode == "chat"
    eng.state = "idle"; w._chat.set_busy(False); w._chat_activity()
    wait(2200)
    assert w.mode == "idle"                                                 # finally: collapsed to the pill


def test_close_button_and_reopen_keep_the_conversation(isl):
    w, eng = isl
    w.show_chat(focus=False); wait(450)
    w._chat_submit("what time is it")
    eng.assistantSaid.emit(Result("It is 3:30 PM.", icon="clock")); wait(300)
    w._chat.close_btn.click(); wait(500)
    assert w.mode == "idle"
    w.show_chat(focus=False); wait(450)                                     # "allowing users to reopen anytime"
    texts = [m[1] for m in w._chat.messages()]
    assert "what time is it" in texts and "It is 3:30 PM." in texts
    w.collapse(); wait(300)
    w._hist_t = time.time() - 3600                                          # long ago: starts fresh
    w.show_chat(focus=False); wait(450)
    assert not w._chat.has_messages()


def test_voice_switch_allows_or_silences_speaking(isl):
    w, eng = isl
    w.show_chat(focus=False); wait(450)
    assert not Config.flag("IslandSpeak", False)
    w._chat.voice_btn2.click(); wait(100)
    assert Config.flag("IslandSpeak", False)
    w._chat.voice_btn2.click(); wait(100)
    assert not Config.flag("IslandSpeak", False)
    eng.muted = True; eng.mutedChanged.emit(True); wait(50)                 # muted everywhere in the title bar -> the button says so
    assert "muted everywhere" in w._chat.voice_btn2.toolTip().lower()


def test_orb_look_has_no_background_and_bar_look_does(isl):
    w, eng = isl
    Config.save({"IslandListenStyle": "Orb", "IslandOrbSize": "96"}); w.reload_settings()
    eng.set_state("listening"); wait(300)
    assert w._bare is True and w._glass
    eng.set_state("idle"); wait(200)
    Config.save({"IslandListenStyle": "Bar"}); w.reload_settings()
    eng.set_state("listening"); wait(450)
    assert w._bare is False
    eng.set_state("idle")


def test_orb_size_is_capped(isl):
    w, eng = isl
    Config.save({"IslandOrbSize": "999", "OrbStyle": "Aura"})
    assert w._orb_dims() == (150, 150)
    Config.save({"IslandOrbSize": "5"})
    assert w._orb_dims()[1] == 56
    Config.save({"OrbStyle": "Glass"})


def test_notch_shape_is_attached_to_the_top_and_blends(isl):
    w, eng = isl
    Config.save({"IslandShape": "Notch"}); w.reload_settings(); wait(400)
    from PyQt5.QtCore import QRectF
    idle = w._shape_path(QRectF(300, 0, 76, 22)).boundingRect()
    big = w._shape_path(QRectF(100, 0, 480, 300)).boundingRect()
    assert idle.top() == 0 and big.top() == 0                               # flush with the screen edge
    assert big.width() > 480 and big.height() == pytest.approx(300, abs=1)  # shoulders flare out past the body
    assert w._top() == 0
    Config.save({"IslandShape": "Pill"}); w.reload_settings()


def test_answers_with_widget_cards_show_the_designed_widgets(isl):
    w, eng = isl
    eng.assistantSaid.emit(Result("It's 31 degrees.", card={"type": "weather", "city": "Ahmedabad", "temp": 31, "desc": "partly cloudy", "feels": 34, "humidity": 42, "wind": 11}))
    wait(500)
    assert w.mode == "widget"


def test_island_follows_the_music_with_a_wave(isl):
    from Backend.NowPlaying import Track
    w, eng = isl
    assert not w._wave_on()
    eng.track = Track(title="Faded", artist="Alan Walker", app="Spotify", status="playing")
    eng.nowPlaying.emit(eng.track); wait(500)
    assert w._wave_on() and w._beat_timer.isActive()
    eng.nowPlaying.emit(Track()); wait(1500)
    assert not w._wave_on()


def test_a_picture_in_progress_shows_on_the_idle_island(isl):
    w, eng = isl
    eng.imageEvent.emit({"type": "image_start", "job": "j9", "prompt": "x", "n": 1}); wait(500)
    assert getattr(w, "_gen_dots", None) is not None
    eng.imageEvent.emit({"type": "image_error", "job": "j9", "error": "nope"}); wait(500)
    assert w.mode == "result"                                               # the failure is shown, not swallowed


def test_voice_requests_still_show_listening_while_chat_history_is_kept(isl):
    w, eng = isl
    w.show_chat(focus=False); wait(450)
    w._chat_submit("hello"); wait(100)
    eng.set_state("listening"); wait(450)
    assert w.mode == "listening"
    eng.set_state("idle"); wait(300)
    assert any(m[1] == "hello" for m in w._hist)
