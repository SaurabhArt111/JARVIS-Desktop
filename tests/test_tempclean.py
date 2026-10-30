# -*- coding: utf-8 -*-
import os
import time

import pytest

from Backend.core import Safety, TempClean


def _old(path, age=3600):
    t = time.time() - age
    os.utime(path, (t, t))


@pytest.fixture()
def tmp(tmp_path):
    root = tmp_path / "Temp"
    root.mkdir()
    return root


def test_phrasings_that_mean_only_the_temp_files():
    for t in ("clear the temp files in my pc", "delete all temp files", "clean %temp%", "clear AppData\\Local\\Temp", "Jarvis, please clean temp files on my Windows PC",
              "free up space by clearing temporary files", "empty the temp folder", "can you remove all the temporary files"):
        assert TempClean.is_temp_cleanup_request(t), t


def test_anything_else_in_the_request_keeps_the_delete_ban():
    for t in ("delete temp files and my photos", "delete temp files in C:\\Windows", "delete my documents", "clear temp and downloads",
              "remove the temp folder in system32", "clear cache", "delete C:\\Windows\\Temp", "wipe the temp files and uninstall chrome", "", "open temp"):
        assert not TempClean.is_temp_cleanup_request(t), t
        assert Safety.is_temp_cleanup_request(t) is False
    assert Safety.is_delete_request("delete my documents")                      # the ban itself is unchanged


def test_removes_old_files_and_empty_folders(tmp):
    (tmp / "a.tmp").write_bytes(b"x" * 2048)
    d = tmp / "sub" / "deep"; d.mkdir(parents=True)
    (d / "b.tmp").write_bytes(b"y" * 1024)
    for p in (tmp / "a.tmp", d / "b.tmp"):
        _old(p)
    rep = TempClean.clean([tmp])
    assert rep.files == 2 and rep.freed == 3072 and rep.dirs == 2
    assert list(tmp.iterdir()) == [] and tmp.exists()                           # the Temp folder itself stays
    assert "cleared 2 temp files" in rep.summary()


def test_dry_run_changes_nothing(tmp):
    (tmp / "a.tmp").write_bytes(b"x" * 10); _old(tmp / "a.tmp")
    rep = TempClean.clean([tmp], dry_run=True)
    assert rep.files == 1 and (tmp / "a.tmp").exists()


def test_brand_new_files_are_left_alone(tmp):
    (tmp / "fresh.tmp").write_bytes(b"x")
    rep = TempClean.clean([tmp])
    assert rep.files == 0 and rep.young == 1 and (tmp / "fresh.tmp").exists()


def test_files_that_cannot_be_removed_are_skipped_not_forced(tmp, monkeypatch):
    for n in ("busy.tmp", "free.tmp"):
        (tmp / n).write_bytes(b"x"); _old(tmp / n)
    real = os.unlink
    def locked(p, *a, **k):
        if str(p).endswith("busy.tmp"):
            raise PermissionError("in use")
        return real(p, *a, **k)
    monkeypatch.setattr(os, "unlink", locked)
    monkeypatch.setattr(os, "chmod", lambda *a, **k: None)
    rep = TempClean.clean([tmp])
    assert rep.files == 1 and rep.in_use == 1
    assert (tmp / "busy.tmp").exists() and not (tmp / "free.tmp").exists()
    assert "in use" in rep.summary()


def test_a_folder_with_a_locked_file_stays(tmp, monkeypatch):
    d = tmp / "app"; d.mkdir()
    (d / "lock.dat").write_bytes(b"x"); _old(d / "lock.dat")
    monkeypatch.setattr(os, "unlink", lambda p, *a, **k: (_ for _ in ()).throw(PermissionError("in use")))
    monkeypatch.setattr(os, "chmod", lambda *a, **k: None)
    rep = TempClean.clean([tmp])
    assert d.exists() and (d / "lock.dat").exists() and rep.dirs == 0


def test_pyinstaller_and_jarvis_folders_are_never_touched(tmp, monkeypatch):
    mei = tmp / "_MEI123456"; mei.mkdir(); (mei / "base_library.zip").write_bytes(b"z"); _old(mei / "base_library.zip")
    other = tmp / "_MEI999"; other.mkdir(); (other / "x.dll").write_bytes(b"z"); _old(other / "x.dll")
    mine = tmp / "JarvisHome"; mine.mkdir(); (mine / "Data.json").write_text("{}"); _old(mine / "Data.json")
    monkeypatch.setattr(TempClean.sys, "_MEIPASS", str(mei), raising=False)
    from Backend.core import Config
    monkeypatch.setattr(Config, "APP_HOME", mine)
    rep = TempClean.clean([tmp])
    assert (mei / "base_library.zip").exists() and (other / "x.dll").exists() and (mine / "Data.json").exists()
    assert rep.kept == 3


def test_only_folders_called_temp_are_ever_emptied(tmp_path):
    other = tmp_path / "Documents"; other.mkdir(); (other / "thesis.docx").write_bytes(b"precious"); _old(other / "thesis.docx")
    rep = TempClean.clean([other])
    assert (other / "thesis.docx").exists() and rep.roots == []
    assert not TempClean.is_temp_root(tmp_path.anchor or "/")
    assert not TempClean.is_temp_root(tmp_path / "missing")
    assert "couldn't find" in rep.summary()


def test_links_are_not_followed(tmp, tmp_path):
    outside = tmp_path / "Outside"; outside.mkdir(); (outside / "keep.txt").write_text("keep"); _old(outside / "keep.txt")
    try:
        os.symlink(outside, tmp / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("no symlinks here")
    TempClean.clean([tmp])
    assert (outside / "keep.txt").exists()


def test_no_default_folders_off_windows():
    if not TempClean.IS_WIN:
        assert TempClean.temp_roots() == []                                      # never /tmp on a non-Windows box


def test_time_limit_stops_the_work(tmp):
    for i in range(5):
        (tmp / f"{i}.tmp").write_bytes(b"x"); _old(tmp / f"{i}.tmp")
    rep = TempClean.clean([tmp], time_limit_s=-1)
    assert rep.timed_out and rep.files == 0
    assert "stopped" in rep.summary()


def test_run_gives_a_result_and_the_engine_hook_is_wired(tmp, monkeypatch):
    (tmp / "a.tmp").write_bytes(b"x"); _old(tmp / "a.tmp")
    monkeypatch.setattr(TempClean, "temp_roots", lambda: [str(tmp)])
    r = TempClean.run()
    assert r.ok and r.icon == "wind" and "cleared 1 temp file" in r.text
    import inspect
    from Backend.core import Engine
    assert "is_temp_cleanup_request" in inspect.getsource(Engine.Engine._process)
