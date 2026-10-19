# -*- coding: utf-8 -*-
import pytest

from Backend import NowPlaying as NP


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
    from Backend import Tools
    monkeypatch.setattr(NP, "get_track", lambda *a, **k: NP.Track(title="Faded", artist="Alan Walker", app="Spotify", status="playing"))
    out = Tools.execute("media", {"action": "now_playing"}, object())
    assert out.ok and "Faded" in out.text and "Alan Walker" in out.text and out.result.card["type"] == "music" and out.info
    monkeypatch.setattr(NP, "get_track", lambda *a, **k: NP.Track())
    assert "Nothing is playing" in Tools.execute("media", {"action": "now_playing"}, object()).text
