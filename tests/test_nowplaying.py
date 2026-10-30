# -*- coding: utf-8 -*-
import pytest

from Backend.integrations import NowPlaying as NP


@pytest.mark.parametrize("proc,title,expected", [
    ("Spotify.exe", "Alan Walker - Faded", ("Faded", "Alan Walker", "Spotify")),
    ("Spotify.exe", "Spotify Free", None),
    ("chrome.exe", "(3) Lofi Girl - beats to relax/study to - YouTube - Google Chrome", ("Lofi Girl - beats to relax/study to", "", "YouTube in Chrome")),
    ("msedge.exe", "Arijit Singh Songs - YouTube and 3 more pages - Personal - Microsoft\u200b Edge", ("Arijit Singh Songs", "", "YouTube in Edge")),
    ("chrome.exe", "New Tab - Google Chrome", None),
    ("vlc.exe", "movie.mkv - VLC media player", ("movie.mkv", "", "VLC"))])
def test_titles_become_tracks(proc, title, expected):
    assert NP.parse_window_title(proc, title) == expected


def test_a_track_describes_itself_honestly():
    t = NP.Track(title="Faded", artist="Alan Walker", app="Spotify", status="playing")
    assert t.describe() == "\u201cFaded\u201d by Alan Walker is playing on Spotify."
    assert NP.Track().describe() == "Nothing is playing." and not NP.Track().has_track


def test_position_advances_while_playing_but_never_past_the_end():
    import time
    t = NP.Track(title="x", status="playing", position=10, duration=12, stamp=time.time() - 30)
    assert t.live_position() == 12
    p = NP.Track(title="x", status="paused", position=10, duration=100, stamp=time.time() - 30)
    assert p.live_position() == 10


def test_the_media_tool_answers_which_song_is_playing(monkeypatch):
    from Backend.ai import Tools
    monkeypatch.setattr(NP, "get_track", lambda *a, **k: NP.Track(title="Faded", artist="Alan Walker", app="Spotify", status="playing"))
    out = Tools.execute("media", {"action": "now_playing"}, object())
    assert out.ok and "Faded" in out.text and "Alan Walker" in out.text and out.result.card["type"] == "music" and out.info
    monkeypatch.setattr(NP, "get_track", lambda *a, **k: NP.Track())
    assert "Nothing is playing" in Tools.execute("media", {"action": "now_playing"}, object()).text


# ------------------------------------------------------------------------------------------- video detection (StreamSync)
def _world(monkeypatch, wins):
    """Two displays and the given windows, as Windows' window list would report them."""
    from Backend.system import WindowControl as WC
    mons = [WC.Monitor(1, "A", 0, 0, 1920, 1080, 0, 0, 1920, 1040, True), WC.Monitor(2, "B", 1920, 0, 2560, 1440, 1920, 0, 2560, 1392)]
    monkeypatch.setattr(NP, "IS_WIN", True)
    monkeypatch.setattr(WC, "list_windows", lambda include_minimized=True: wins)
    monkeypatch.setattr(WC, "list_monitors", lambda fresh=False: mons)
    from Backend.integrations import Media
    monkeypatch.setattr(Media, "playing_processes", lambda max_age=0.0: ["chrome"])


def _win(hwnd, title, process, monitor, rect, active=False):
    from Backend.system import WindowControl as WC
    return WC.Win(hwnd, title, process, 100 + hwnd, monitor, False, False, active, rect)


def _track(title="Peaky Blinders S01E01", app="YouTube in Chrome", app_id="chrome"):
    return NP.Track(title=title, app=app, app_id=app_id, status="playing")


def test_a_fullscreen_video_is_found_on_its_display(monkeypatch):
    """Regression: the window list's field is `active`; the video detection asked for `focused`, which does not exist, failed quietly and never
    reported any video - so the island could never turn into the StreamSync bar."""
    _world(monkeypatch, [_win(1, "Peaky Blinders S01E01 - YouTube - Google Chrome", "chrome", 2, (1920, 0, 4480, 1440), active=True),
                         _win(2, "Notes", "notepad", 1, (100, 100, 800, 600))])
    v = NP.video_state(_track())
    assert v is not None and v.display == 2 and v.fullscreen and v.hwnd == 1


def test_a_video_in_a_normal_window_still_counts_and_knows_its_display(monkeypatch):
    _world(monkeypatch, [_win(1, "Peaky Blinders S01E01 - YouTube - Google Chrome", "chrome", 1, (200, 100, 1400, 800), active=True)])
    v = NP.video_state(_track())
    assert v is not None and v.display == 1 and not v.fullscreen


def test_with_several_browser_windows_the_one_playing_the_video_wins(monkeypatch):
    _world(monkeypatch, [_win(1, "Inbox - Gmail - Google Chrome", "chrome", 1, (0, 0, 1920, 1080), active=True),
                         _win(2, "Peaky Blinders S01E01 - YouTube - Google Chrome", "chrome", 2, (2000, 50, 3200, 800))])
    v = NP.video_state(_track())
    assert v is not None and v.hwnd == 2 and v.display == 2                    # not the focused full-screen mail window on the other display


def test_music_is_never_a_video(monkeypatch):
    _world(monkeypatch, [_win(1, "Faded - Alan Walker - YouTube Music - Google Chrome", "chrome", 1, (0, 0, 1920, 1080), active=True)])
    assert NP.video_state(_track("Faded", "YouTube Music in Chrome")) is None


def test_a_player_that_does_not_talk_to_windows_is_found_by_its_sound(monkeypatch):
    from Backend.integrations import Media
    _world(monkeypatch, [_win(5, "movie.mkv - Some Player", "someplayer", 1, (0, 0, 1920, 1080), active=True),
                         _win(6, "Docs", "winword", 1, (0, 0, 1920, 1080))])
    monkeypatch.setattr(Media, "playing_processes", lambda max_age=0.0: ["someplayer"])
    v = NP.video_state(NP.Track(app="Someplayer", app_id="someplayer", status="playing", source="window"))
    assert v is not None and v.hwnd == 5 and v.fullscreen


def test_nothing_playing_means_no_video(monkeypatch):
    _world(monkeypatch, [_win(1, "Peaky Blinders - YouTube - Google Chrome", "chrome", 1, (0, 0, 1920, 1080))])
    assert NP.video_state(NP.Track(title="x", status="paused")) is None and NP.video_state(None) is None


def test_a_fullscreen_game_is_recognised_from_windows_own_state_even_when_quiet(monkeypatch):
    _world(monkeypatch, [_win(1, "Forza Horizon 5", "forzahorizon5", 2, (1920, 0, 4480, 1440), active=True),
                         _win(2, "Notes", "notepad", 1, (100, 100, 800, 600))])
    monkeypatch.setattr(NP, "_notification_state", lambda: 3)                 # a Direct3D full-screen application is running
    g = NP.game_state()
    assert g is not None and g.kind == "game" and g.display == 2 and g.hwnd == 1 and g.title == "Forza Horizon 5"
    monkeypatch.setattr(NP, "_notification_state", lambda: 2)                 # an ordinary busy / full-screen window is not a game
    assert NP.game_state() is None
    monkeypatch.setattr(NP, "_notification_state", lambda: 3)
    _world(monkeypatch, [_win(2, "Notes", "notepad", 1, (100, 100, 800, 600), active=True), _win(3, "Desktop", "explorer", 1, (0, 0, 1920, 1080))])
    assert NP.game_state() is None                                            # the shell filling the display is not a game


def test_taskbar_style_falls_back_to_the_windows_settings():
    from Frontend.GUI.island import taskbarstyle as T
    st = T.current(None)
    assert st["rgb"] == T.DARK_RGB and not st["light"] and 200 < st["alpha"] <= 255 and not st["sampled"]
    assert T.lightness((243, 243, 243)) > 150 > T.lightness((32, 32, 32))
    pts = T.probe_points(1000, 1047)
    assert len(pts) >= 4 and all(y == 1047 for _x, y in pts) and min(x for x, _ in pts) < 1000 < max(x for x, _ in pts)
    assert T.sample_pixels(pts) is None                                       # no screen to read off Windows
