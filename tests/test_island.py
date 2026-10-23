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


def test_chat_panel_is_visible_even_when_it_resizes_while_opening(isl):
    """Regression: a panel that asks for a new height during the open animation (history loads, a message arrives) used to cancel the
    pending 'reveal' step, leaving an empty BLACK island. The panel must always become visible."""
    import datetime as dt
    w, eng = isl
    now = dt.datetime.now().isoformat(timespec="seconds")
    w._hist = [("user", f"earlier message {i}", now, None) for i in range(4)] + [("assistant", "an answer " * 12, now, None)]
    w._hist_t = time.time()
    w.show_chat(focus=False)
    wait(5)                                              # ...a resize request lands in the middle of the 360 ms open animation
    w._chat_resized()
    wait(900)
    assert w.mode == "chat" and w._chat.isVisible()
    assert w._content is w._chat and w._content.graphicsEffect() is None      # fully revealed, no leftover fade effect


# ------------------------------------------------------------------------------------------------- shapes + StreamSync
def _video(display=1, title="Peaky Blinders S01E01", hwnd=77):
    from Backend.NowPlaying import Track, VideoState
    t = Track(title=title, app="YouTube in Chrome", status="playing", position=120, duration=3000)
    t.video = VideoState(title, "YouTube in Chrome", display, True, hwnd)
    return t


def test_a_video_on_the_islands_display_turns_it_into_the_streamsync_bar(isl):
    w, eng = isl
    eng.track = _video(display=1)
    eng.nowPlaying.emit(eng.track); wait(600)
    assert w.mode == "stream"
    w2 = w._pill.width()
    from Frontend.GUI import islandshapes
    assert w2 == pytest.approx(islandshapes.stream_size(1.0)[0], abs=3) or w._morph.state() != 0


def test_a_video_on_another_display_leaves_the_island_in_its_normal_idle_state(isl):
    w, eng = isl
    eng.track = _video(display=2)                          # the test machine has one display: display 2 is "somewhere else"
    eng.nowPlaying.emit(eng.track); wait(600)
    assert w.mode == "idle"


def test_waking_jarvis_overrides_streamsync_and_returns_to_it_afterwards(isl):
    w, eng = isl
    eng.track = _video(display=1)
    eng.nowPlaying.emit(eng.track); wait(500)
    assert w.mode == "stream"
    eng.set_state("listening"); wait(450)
    assert w.mode == "listening"                           # "the island should expand into the current Listening state"
    eng.set_state("idle"); wait(700)
    assert w.mode == "stream"                              # the video is still playing: back to the bar


def test_clicking_the_streamsync_bar_opens_its_options_and_it_comes_back(isl):
    w, eng = isl
    eng.track = _video(display=1)
    eng.nowPlaying.emit(eng.track); wait(500)
    w._single_click(); wait(600)
    assert w.mode == "streamopts" and w._stream_panel is not None
    w.collapse(); wait(500)
    assert w.mode == "stream"


def test_hide_for_this_video_goes_idle_and_a_new_video_brings_the_bar_back(isl):
    w, eng = isl
    eng.track = _video(display=1, hwnd=5)
    eng.nowPlaying.emit(eng.track); wait(500)
    w.show_stream_options(); wait(400)
    w._hide_stream_for_video(); wait(500)
    assert w.mode == "idle"
    eng.nowPlaying.emit(eng.track); wait(300)              # the same video keeps being hidden
    assert w.mode == "idle"
    eng.track = _video(display=1, hwnd=6, title="Another video")
    eng.nowPlaying.emit(eng.track); wait(500)
    assert w.mode == "stream"


def test_pausing_does_not_flicker_but_stopping_ends_streamsync(isl):
    w, eng = isl
    eng.track = _video(display=1)
    eng.nowPlaying.emit(eng.track); wait(500)
    eng.track.status = "paused"
    eng.nowPlaying.emit(eng.track); wait(1200)
    assert w.mode == "stream"                              # 3 s grace: a pause or a seek must not make the bar blink
    wait(2600)
    assert w.mode == "idle"


def test_the_setting_turns_streamsync_off(isl):
    w, eng = isl
    Config.save({"IslandStreamSync": "Off"})
    eng.track = _video(display=1)
    eng.nowPlaying.emit(eng.track); wait(500)
    assert w.mode == "idle"
    Config.save({"IslandStreamSync": "On"})


@pytest.mark.parametrize("shape,anchored_bottom", [("Pill", False), ("Notch", False), ("Taskbar", True)])
def test_every_shape_shows_idle_chats_and_returns(isl, shape, anchored_bottom):
    from PyQt5.QtCore import QRectF
    w, eng = isl
    Config.save({"IslandShape": shape}); w.reload_settings(); wait(450)
    r = w._pill
    assert (r.bottom() == pytest.approx(w.height(), abs=1)) is anchored_bottom or not anchored_bottom   # the taskbar shape stands on the bottom edge
    w.show_chat(focus=False); wait(700)
    assert w.mode == "chat" and w._chat.isVisible() and w._chat.y() >= 0
    if anchored_bottom:
        assert w._pill.bottom() == pytest.approx(w.height(), abs=2) and w._pill.top() > 100      # it grew UPWARD from the taskbar
    else:
        assert w._pill.top() <= 12
    w.collapse(); wait(500)
    assert w.mode == "idle"
    Config.save({"IslandShape": "Pill"}); w.reload_settings()


def test_outlines_blend_without_jumps_and_stay_attached_to_their_edge():
    from PyQt5.QtCore import QRectF
    from Frontend.GUI import islandshapes as S
    for kind, attached in (("notch", "top"), ("taskbar", "bottom")):
        prev = None
        for extra in range(0, 80, 4):
            h = 30 + extra
            r = QRectF(100, 0 if attached == "top" else 300 - h, 300, h)
            bb = S.outline(r, kind, 30).boundingRect()
            if attached == "top":
                assert bb.top() == pytest.approx(0, abs=0.6)
            else:
                assert bb.bottom() == pytest.approx(300, abs=0.6)
            if prev is not None:
                assert abs(bb.width() - prev.width()) < 16 and abs(bb.height() - prev.height()) < 6     # smooth growth: no pop
            prev = bb
