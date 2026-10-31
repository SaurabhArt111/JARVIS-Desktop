# -*- coding: utf-8 -*-
"""Where things go: settings in the hidden JarvisData folder, pictures in Pictures\\Jarvis, writing in Documents\\Jarvis."""
from pathlib import Path

from Backend.core import Config


def test_old_env_moves_into_jarvisdata_once(tmp_path):
    old = tmp_path / ".env"; old.write_text("Username=Tony\n")
    new = tmp_path / "JarvisData" / "config.env"
    assert Config.move_config(new, old) is True
    assert new.read_text() == "Username=Tony\n" and not old.exists()
    old.write_text("Username=Other\n")
    assert Config.move_config(new, old) is False and new.read_text() == "Username=Tony\n"      # never overwritten


def test_settings_file_is_not_a_visible_env_by_default():
    assert Config.CONFIG_DIR.name == "JarvisData"
    assert Config.ENV_PATH.name != ".env" or "JARVIS_ENV" in __import__("os").environ


def test_pictures_and_documents_live_in_the_users_folders():
    assert Config.PICTURES_DIR == Path(__import__("os").environ["JARVIS_PICTURES"]) and Config.PICTURES_DIR.name == "Jarvis"
    from Backend.integrations import ImageGeneration
    assert ImageGeneration.IMAGE_FOLDER == Config.PICTURES_DIR
    assert Config.CONTENT_DIR.parent.name == "Documents"


def test_older_pictures_and_documents_are_moved_once(monkeypatch, tmp_path):
    data, pics, docs = tmp_path / "Data", tmp_path / "P", tmp_path / "D"
    (data / "Images").mkdir(parents=True); (data / "Content").mkdir()
    (data / "Images" / "fox.png").write_bytes(b"png"); (data / "Content" / "letter.txt").write_text("hi")
    monkeypatch.setattr(Config, "DATA_DIR", data); monkeypatch.setattr(Config, "PICTURES_DIR", pics); monkeypatch.setattr(Config, "CONTENT_DIR", docs)
    assert sorted(Config.move_old_files()) == ["fox.png", "letter.txt"]
    assert (pics / "fox.png").exists() and (docs / "letter.txt").exists() and not (data / "Images").exists()


def test_documents_jarvis_writes_go_to_documents(monkeypatch, tmp_path):
    from Backend.ai import Tools
    from Backend.system import Automation
    monkeypatch.setattr(Tools, "CONTENT_DIR", tmp_path / "Docs"); monkeypatch.setattr(Automation, "CONTENT_DIR", tmp_path / "Docs")
    o = Tools.execute("save_document", {"title": "Leave request", "content": "Dear manager...", "open": False}, None)
    assert o.ok and (tmp_path / "Docs" / "leave_request.txt").read_text() == "Dear manager..."
