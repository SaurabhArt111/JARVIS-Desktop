# -*- coding: utf-8 -*-
"""Dynamic Island behaviour (offscreen): tap-to-chat, growth with a height cap, inactivity collapse, history, voice switch, Orb / Bar looks."""
import time

import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from Backend.core import Config
from Backend.core.Result import Result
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
    from Frontend.GUI.island.island import DynamicIsland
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
    from Frontend.GUI.island.islandchat import HEADER_H, INPUT_H, MAX_LIST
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
    from Backend.integrations.NowPlaying import Track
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
    assert w._gen_active() and w.mode == "idle"                              # painted on the island itself (no child widgets to leave behind)
    from Frontend.GUI.island import islandshapes
    assert w.pill.width() >= islandshapes.gen_size("pill", 1.0)[0] - 1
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
    from Backend.integrations.NowPlaying import Track, VideoState
    t = Track(title=title, app="YouTube in Chrome", status="playing", position=120, duration=3000)
    t.video = VideoState(title, "YouTube in Chrome", display, True, hwnd)
    return t


def test_a_video_on_the_islands_display_turns_it_into_the_streamsync_bar(isl):
    w, eng = isl
    eng.track = _video(display=1)
    eng.nowPlaying.emit(eng.track); wait(600)
    assert w.mode == "stream"
    w2 = w._pill.width()
    from Frontend.GUI.island import islandshapes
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
    from Frontend.GUI.island import islandshapes as S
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


# ------------------------------------------------------------------------------------------------- "Creating image…" can never stick
def test_a_lost_done_event_cannot_leave_creating_image_on_the_island(isl):
    """The reported bug: the picture was delivered but the island still said 'Creating image…'. The label is painted from the jobs' real
    state now, so even when the 'done' event never arrives the idle island returns to normal by itself."""
    from Backend.integrations import ImageGeneration as IG
    w, eng = isl
    normal = w._idle_size()[0]
    job = IG.Job("lost1", "a cat")
    IG._jobs["lost1"] = job
    eng.imageEvent.emit({"type": "image_start", "job": "lost1", "prompt": "a cat", "n": 1}); wait(500)
    assert w._gen_active() and w.pill.width() > normal
    job.status = "done"                                                     # ...and no image_done event is ever delivered
    wait(1800)
    assert not w._gen_active() and not w._gen_jobs
    assert w.mode == "idle" and w.pill.width() == pytest.approx(normal, abs=2)
    assert not w._gen_watch.isActive()


def test_a_forgotten_picture_job_expires(isl):
    from Frontend.GUI.island.island import GEN_STALE_S
    w, eng = isl
    w._gen_jobs["ancient"] = time.time() - GEN_STALE_S - 5
    w._gen_chk = 0.0
    assert not w._gen_active() and not w._gen_jobs


def test_the_creating_image_label_is_painted_not_a_widget(isl):
    from PyQt5.QtWidgets import QLabel
    w, eng = isl
    eng.imageEvent.emit({"type": "image_start", "job": "p1", "prompt": "x", "n": 1}); wait(400)
    assert not [c for c in w.findChildren(QLabel) if "Creating" in c.text()]
    img = w.grab().toImage()
    assert not img.isNull()
    eng.imageEvent.emit({"type": "image_done", "job": "p1", "paths": [], "prompt": "x"}); wait(300)


# ------------------------------------------------------------------------------------------------- chat session: 5 minutes
def _talk(w, n=2):
    for i in range(n):
        w._hist_add("user", f"question {i}")
        w._hist_add("assistant", f"answer {i}")


def test_chatting_again_within_five_minutes_reopens_the_whole_conversation(isl):
    w, eng = isl
    _talk(w)
    w._hist_t = time.time() - 4 * 60
    assert w._session_live()
    w.show_chat(focus=False); wait(500)
    assert w._chat.has_messages() and not w._chat.is_compact()
    assert w._chat.scroll.isVisible() and w.pill.height() > 150


def test_after_five_minutes_a_small_input_bar_opens_and_the_old_chat_is_gone(isl):
    w, eng = isl
    _talk(w)
    w._hist_t = time.time() - 5 * 60 - 5
    assert not w._session_live()
    w.show_chat(focus=False); wait(500)
    assert not w._chat.has_messages() and w.pill.height() < 80
    assert w._hist == []                                                   # a new session starts clean
    w._hist_add("user", "hello again")
    assert [m[1] for m in w._hist] == ["hello again"]


def test_a_message_after_the_session_ended_starts_a_new_one(isl):
    w, eng = isl
    _talk(w)
    w._hist_t = time.time() - 3600
    w._hist_add("user", "fresh start")
    assert [m[1] for m in w._hist] == ["fresh start"] and w._session_live()


def test_the_session_length_is_a_setting(isl):
    w, eng = isl
    _talk(w)
    Config.save({"IslandChatSession": "1"})
    w._hist_t = time.time() - 90
    assert not w._session_live()
    Config.save({"IslandChatSession": "10"})
    assert w._session_live()
    Config.save({"IslandChatSession": "0"})                                # 0 = never keep the conversation: always the small bar
    w._hist_t = time.time()
    assert not w._session_live()
    Config.save({"IslandChatSession": "5"})


def test_a_conversation_stays_open_for_the_session_but_the_bare_bar_folds_quickly(isl):
    w, eng = isl
    Config.save({"IslandChatCollapse": "1"})
    _talk(w)
    w.show_chat(focus=False); wait(500)
    w._last_activity = time.time() - 120                                   # two quiet minutes: a conversation is not folded away after 4 seconds
    w._chat_tick(); wait(50)
    assert w.mode == "chat"
    w._last_activity = time.time() - 5 * 60 - 2                            # ...but after the whole session of inactivity it closes
    w._chat_tick(); wait(500)
    assert w.mode == "idle"
    w._hist = []
    w.show_chat(focus=False); wait(500)                                    # just the input bar: the short timer applies
    w._last_activity = time.time() - 3
    w._chat_tick(); wait(500)
    assert w.mode == "idle"
    Config.save({"IslandChatCollapse": "4"})


def test_the_conversation_can_be_minimised_to_the_input_bar_and_comes_back(isl):
    w, eng = isl
    _talk(w)
    w.show_chat(focus=False); wait(500)
    tall = w.pill.height()
    w._chat.min_btn.click(); wait(500)
    assert w._chat.is_compact() and w.pill.height() < 80 < tall
    assert w._chat.expand_btn.isVisibleTo(w._chat) and w._compact_pref
    w.collapse(); wait(400)
    w.show_chat(focus=False); wait(500)                                    # reopened within the session: still just the bar
    assert w._chat.is_compact() and w._chat.has_messages()
    w._chat._send_text = None
    w._chat_submit("one more thing"); wait(500)                            # a new message brings the conversation back
    assert not w._chat.is_compact() and w.pill.height() > 150 and not w._compact_pref
    w._chat.min_btn.click(); wait(300)
    w._chat.expand_btn.click(); wait(500)
    assert not w._chat.is_compact()


# ------------------------------------------------------------------------------------------------- Taskbar island: exact placement
class _M:
    def __init__(self, i, x, y, w, h, wh, primary=False):
        self.index, self.x, self.y, self.w, self.h, self.primary = i, x, y, w, h, primary
        self.wx, self.wy, self.ww, self.wh = x, y, w, wh


def test_the_taskbar_island_sits_exactly_on_top_of_the_taskbar():
    from Frontend.GUI.island.island import TASKBAR_OVERLAP, window_origin
    a = _M(1, 0, 0, 1920, 1080, 1040, primary=True)                        # a 40 px taskbar
    b = _M(2, 1920, 0, 2560, 1440, 1392)                                   # 150 % scaling: the window is 1.5x bigger in physical pixels
    for mon, (ww, wh) in ((a, (700, 760)), (b, (1050, 1140))):
        x, y = window_origin(True, mon, ww, wh)
        assert y + wh == mon.wy + mon.wh + TASKBAR_OVERLAP                  # the window's bottom edge IS the taskbar's top edge (+ the small overlap)
        assert x == mon.wx + (mon.ww - ww) // 2
    x, y = window_origin(True, _M(1, 0, 0, 1920, 1080, 1080), 700, 760)     # auto-hidden taskbar: nothing to sink into
    assert y + 760 == 1080


def test_a_fullscreen_video_or_game_drops_the_taskbar_island_to_the_very_bottom():
    from Frontend.GUI.island.island import window_origin
    a = _M(1, 0, 0, 1920, 1080, 1040, primary=True)                        # the taskbar is still "reserved" in the work area, but hidden behind the video
    x, y = window_origin(True, a, 700, 760, fullscreen=True)
    assert y + 760 == 1080 and x == (1920 - 700) // 2                      # flush with the bottom of the display, not 40 px above it
    b = _M(2, 1920, 0, 2560, 1440, 1392)
    assert window_origin(True, b, 1050, 1140, fullscreen=True) == (1920 + (2560 - 1050) // 2, 1440 - 1140)
    assert window_origin(True, a, 700, 760)[1] + 760 == 1040 + 2           # without a full-screen window it still stands on the taskbar
    assert window_origin(False, a, 700, 760, fullscreen=True) == (610, 0)  # top shapes do not care


def test_covers_monitor_tells_fullscreen_from_maximised():
    from Backend.system.WindowControl import covers_monitor
    a = _M(1, 0, 0, 1920, 1080, 1040)
    assert covers_monitor((0, 0, 1920, 1080), a)
    assert covers_monitor((-1, -1, 1921, 1081), a)                         # borderless games overshoot by a pixel
    assert not covers_monitor((0, 0, 1920, 1040), a)                       # maximised: the taskbar is still showing
    assert not covers_monitor((100, 100, 1500, 900), a)


def test_the_island_follows_the_fullscreen_state(isl, monkeypatch):
    """_fullscreen_on only reacts for the Taskbar shape on the display that is actually full screen, and respects the switch."""
    w, _eng = isl
    from Backend.system import WindowControl as WC
    mon = _M(1, 0, 0, 1920, 1080, 1040, primary=True)
    monkeypatch.setattr(WC, "foreground_fullscreen", lambda monitors=None: mon, raising=False)
    w._shape = "Pill"
    assert w._fullscreen_on(mon) is False
    w._shape = "Taskbar"
    assert w._fullscreen_on(mon) is True and w._fs and w._tb_on() is None   # no taskbar to blend with any more
    assert w._fullscreen_on(_M(2, 1920, 0, 1920, 1080, 1040)) is False      # the video is on another display
    real = Config.flag
    monkeypatch.setattr(Config, "flag", lambda k, d=False: False if k == "IslandFullscreenBottom" else real(k, d))
    assert w._fullscreen_on(mon) is False


def test_the_top_shapes_hang_from_the_top_edge_of_their_display():
    from Frontend.GUI.island.island import window_origin
    b = _M(2, 1920, 0, 2560, 1440, 1392)
    assert window_origin(False, b, 1050, 1140) == (1920 + (2560 - 1050) // 2, 0)


def test_the_display_choice_finds_the_right_monitor():
    from Frontend.GUI.island.island import pick_monitor
    a, b = _M(1, 0, 0, 1920, 1080, 1040, primary=True), _M(2, 1920, 0, 2560, 1440, 1392)
    ms = [a, b]
    assert pick_monitor(ms, "cursor", (2500, 300)) is b
    assert pick_monitor(ms, "cursor", (100, 300)) is a
    assert pick_monitor(ms, "cursor", None) is a
    assert pick_monitor(ms, "primary", (2500, 300)) is a
    assert pick_monitor(ms, "2", (100, 300)) is b
    assert pick_monitor(ms, "7", (2500, 300)) is b                         # unknown number: fall back to 'cursor'
    assert pick_monitor([], "cursor", (0, 0)) is None


# ------------------------------------------------------------------------------------------------- StreamSync on every shape
def test_streamsync_also_works_on_the_taskbar_island_and_hangs_from_the_top(isl):
    w, eng = isl
    Config.save({"IslandShape": "Taskbar"}); w.reload_settings(); wait(450)
    assert w._bottom_anchored() and w._pill.bottom() == pytest.approx(w.height(), abs=1)
    eng.track = _video(display=1)
    eng.nowPlaying.emit(eng.track); wait(700)
    assert w.mode == "stream"                                              # (it used to be switched off for this shape)
    assert not w._bottom_anchored() and w._pill.top() == pytest.approx(0, abs=1)
    eng.set_state("listening"); wait(600)
    assert w.mode == "listening" and w._bottom_anchored()                  # waking Jarvis: listening look, back on the taskbar
    eng.set_state("idle"); wait(900)
    assert w.mode == "stream"
    eng.track = _video(display=1); eng.track.status = "stopped"
    eng.nowPlaying.emit(eng.track); wait(3800)
    assert w.mode == "idle" and w._bottom_anchored()
    Config.save({"IslandShape": "Pill"}); w.reload_settings()


def test_streamsync_can_be_limited_to_full_screen_videos(isl):
    w, eng = isl
    Config.save({"IslandStreamFullscreenOnly": "On"}); w.reload_settings()
    t = _video(display=1); t.video.fullscreen = False
    eng.track = t
    eng.nowPlaying.emit(t); wait(500)
    assert w.mode == "idle"                                                # a windowed video leaves the island alone
    t2 = _video(display=1, hwnd=78); t2.video.fullscreen = True
    eng.track = t2
    eng.nowPlaying.emit(t2); wait(600)
    assert w.mode == "stream"
    Config.save({"IslandStreamFullscreenOnly": "Off"}); w.reload_settings()


# ------------------------------------------------------------------------------------------------- the classic flowing Listening / Thinking bar
def test_the_listening_bar_is_the_flowing_glass_one_and_follows_the_voice(isl):
    w, eng = isl
    eng.set_state("listening"); wait(500)
    assert w.mode == "listening" and len(w._glass) == 2                    # the glass orb and the flowing ribbon
    assert not hasattr(w, "_listen") and not w._beat_timer.isActive()      # no extra rim animation any more
    from Frontend.GUI.visuals.glass import GlassOrb
    assert all(isinstance(g, GlassOrb) for g in w._glass) and any(g.ribbon for g in w._glass if hasattr(g, "ribbon"))
    for _ in range(8):
        eng.levelChanged.emit(0.6); wait(30)
    assert not w.grab().toImage().isNull()
    eng.set_state("thinking"); wait(500)
    assert w.mode == "thinking" and w._think_label is not None
    eng.thinkingText.emit("Opening Chrome…"); wait(100)
    assert "Chrome" in w._think_label.text()
    eng.set_state("idle"); wait(500)


@pytest.mark.parametrize("shape", ["Pill", "Notch", "Taskbar"])
def test_the_listening_bar_fills_every_shape(isl, shape):
    w, eng = isl
    Config.save({"IslandShape": shape}); w.reload_settings(); wait(400)
    eng.set_state("listening"); wait(700)
    assert w.mode == "listening"
    # the outline has finished morphing into a panel: the bar sits fully inside it (it used to stay half-way between the bowl and a panel)
    path = w._shape_path(w._pill)
    r = w._pill
    from PyQt5.QtCore import QPointF
    cx, cy = r.center().x(), r.center().y()
    for pt in (QPointF(cx, cy), QPointF(r.left() + 8, cy), QPointF(r.right() - 8, cy), QPointF(cx, r.top() + 5), QPointF(cx, r.bottom() - 5)):
        assert path.contains(pt), pt
    eng.set_state("idle"); wait(500)
    Config.save({"IslandShape": "Pill"}); w.reload_settings()


# ------------------------------------------------------------------------------------------------- Taskbar island blends with the taskbar
def _tb(rgb=(32, 32, 32), light=False, alpha=226):
    return {"rgb": rgb, "alpha": alpha, "light": light, "sampled": True}


def test_the_taskbar_island_takes_the_taskbars_colour_and_transparency(isl):
    w, eng = isl
    Config.save({"IslandShape": "Taskbar", "IslandTaskbarSync": "On"}); w.reload_settings(); wait(450)
    assert w._tb_on() is None and w._pal()["bg"] == "#000000"              # (nothing to read the colour from on this machine: plain black)
    w._tb = _tb((40, 44, 52)); w._tb_key = "x"
    pal = w._pal()
    assert pal["bg"].lower() == "#282c34" and pal["text"] == "#F5F5F7" and pal["bubble"] != "#333336"
    w.update(); img = w.grab().toImage()
    px = img.pixelColor(int(w._pill.center().x()), int(w._pill.center().y() + 6))
    assert (px.red(), px.green(), px.blue()) != (0, 0, 0) and 200 < px.alpha() < 255      # the taskbar's colour, a little see-through
    w._tb = _tb((243, 243, 243), light=True)                               # a light taskbar flips the ink
    pal = w._pal()
    assert pal["bg"].lower() == "#f3f3f3" and pal["text"] == "#14161B"
    Config.save({"IslandTaskbarSync": "Off"})
    assert w._tb_on() is None and w._pal()["bg"] == "#000000"               # the switch turns it off
    Config.save({"IslandTaskbarSync": "On", "IslandShape": "Pill"}); w.reload_settings()
    assert w._tb is None                                                    # other shapes never blend


# ------------------------------------------------------------------------------------------------- StreamSync for full-screen games
def test_a_fullscreen_game_turns_the_island_into_the_streamsync_bar_even_while_quiet(isl):
    from Backend.integrations.NowPlaying import Track, VideoState
    w, eng = isl
    t = Track(status="stopped")                                            # no sound at all (a loading screen, the menu)
    t.video = VideoState("Forza Horizon 5", "Game", 1, True, 99, "game")
    eng.track = t
    eng.nowPlaying.emit(t); wait(700)
    assert w.mode == "stream" and w._video_live()
    t2 = Track(status="stopped"); t2.video = None
    eng.track = t2
    eng.nowPlaying.emit(t2); wait(3800)
    assert w.mode == "idle"
