# -*- coding: utf-8 -*-
"""Data lives in %LOCALAPPDATA%\\Jarvis (not next to the program / in Temp); secrets are sealed on disk and never reach the log."""
import base64
import logging

import pytest

from Backend.core import Config, Secrets


# ------------------------------------------------------------------------------------------------ where the data lives
def test_the_data_home_is_local_appdata_on_windows(monkeypatch, tmp_path):
    monkeypatch.delenv("JARVIS_HOME", raising=False)
    monkeypatch.setattr(Config.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert Config.app_home() == tmp_path / "Local" / "Jarvis"                    # a one-file .exe unpacks into Temp, but its data does not live there


def test_an_explicit_home_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "mine"))
    assert Config.app_home() == tmp_path / "mine"


def test_old_settings_and_data_are_copied_once_and_never_overwritten(tmp_path):
    old = tmp_path / "old"; (old / "Data" / "Notes").mkdir(parents=True); (old / "Data" / "Logs").mkdir(); (old / "Data" / "Sound").mkdir()
    (old / ".env").write_text("Username=Saurabh\nGroqAPIKey=gsk_abcdefghijklmnop\n")
    (old / "Data" / "Notes" / "n1.json").write_text("{}")
    (old / "Data" / "reminders.json").write_text("[1]")
    (old / "Data" / "Logs" / "jarvis.log").write_text("log")
    (old / "Data" / "Sound" / "x.mp3").write_text("mp3")
    env, data = tmp_path / "new" / ".env", tmp_path / "new" / "Data"
    done = Config.migrate_legacy(env, data, sources=[old])
    assert done and env.read_text().startswith("Username=Saurabh")
    assert (data / "Notes" / "n1.json").exists() and (data / "reminders.json").read_text() == "[1]"
    assert not (data / "Logs").exists() and not (data / "Sound").exists()       # logs and generated speech stay behind
    assert (old / ".env").exists() and (old / "Data" / "reminders.json").exists()    # nothing is deleted at the source
    (data / "reminders.json").write_text("[1, 2]")                                # the user carries on in the new place
    assert Config.migrate_legacy(env, data, sources=[old]) == []                  # second start: nothing is copied again
    assert (data / "reminders.json").read_text() == "[1, 2]"


def test_an_existing_new_settings_file_is_not_replaced(tmp_path):
    old = tmp_path / "old"; old.mkdir(); (old / ".env").write_text("Username=Old\n")
    env = tmp_path / "new" / ".env"; env.parent.mkdir(); env.write_text("Username=New\n")
    Config.migrate_legacy(env, tmp_path / "new" / "Data", sources=[old])
    assert env.read_text() == "Username=New\n"


# ------------------------------------------------------------------------------------------------ secrets
@pytest.fixture()
def fake_dpapi(monkeypatch):
    """Stand-in for Windows' DPAPI so the sealing logic can be tested anywhere (the real one is tied to the Windows account)."""
    monkeypatch.setattr(Secrets, "IS_WIN", True)
    monkeypatch.setattr(Secrets, "_encrypt", lambda b: b"SEALED" + base64.b64encode(b[::-1]))
    monkeypatch.setattr(Secrets, "_decrypt", lambda b: base64.b64decode(b[6:])[::-1])


def test_secrets_round_trip_and_the_file_never_holds_the_key(fake_dpapi, monkeypatch, tmp_path):
    env = tmp_path / ".env"
    monkeypatch.setattr(Config, "ENV_PATH", env)
    monkeypatch.setitem(Config._cache, "values", {})
    monkeypatch.setitem(Config._cache, "mtime", None)
    key = "gsk_0123456789abcdefghij"
    Config.save({"GroqAPIKey": key, "Username": "Sir"})
    text = env.read_text()
    assert key not in text and "dpapi:" in text and "Username=Sir" in text       # sealed on disk; ordinary settings stay readable
    Config._cache["checked"] = 0.0
    assert Config.get("GroqAPIKey") == key                                         # opened again when read
    Config.save({"GroqAPIKey": key})
    assert env.read_text() == text                                                 # unchanged value: the file is not rewritten


def test_plain_keys_from_an_old_install_are_sealed_on_first_start(fake_dpapi, monkeypatch, tmp_path):
    env = tmp_path / ".env"; env.write_text("GroqAPIKey=gsk_0123456789abcdefghij\nUsername=Sir\n")
    monkeypatch.setattr(Config, "ENV_PATH", env)
    assert Config.seal_secrets() == 1
    assert "gsk_0123456789" not in env.read_text() and Config.seal_secrets() == 0


def test_a_key_sealed_for_another_account_is_empty_not_an_error(fake_dpapi, monkeypatch):
    def boom(_):
        raise OSError("different user")
    monkeypatch.setattr(Secrets, "_decrypt", boom)
    assert Secrets.unprotect("dpapi:AAAA") == ""


def test_non_windows_keeps_values_as_they_are(monkeypatch):
    monkeypatch.setattr(Secrets, "IS_WIN", False)
    assert Secrets.protect("gsk_0123456789abcdefghij") == "gsk_0123456789abcdefghij"


def test_which_names_are_secret():
    for n in ("GroqAPIKey", "CohereAPIKey", "OpenAIAPIKey", "HuggingFaceToken", "PollinationsAPIKey", "TelegramBotToken"):
        assert Secrets.is_secret_name(n), n
    for n in ("Username", "IslandShape", "Hotkey", "AppIcon"):
        assert not Secrets.is_secret_name(n), n


def test_keys_are_scrubbed_from_text_and_from_the_log():
    txt = "request failed: https://x/?api_key=abcd1234efgh5678 header Bearer abcdefghijklmnopqrstuv key gsk_0123456789abcdefghij AIzaSyA1234567890abcdefghijklmnopqrstuvw"
    out = Secrets.redact(txt)
    for leak in ("abcd1234efgh5678", "abcdefghijklmnopqrstuv", "gsk_0123456789abcdefghij", "AIzaSyA1234567890abcdefghijklmnopqrstuvw"):
        assert leak not in out, leak
    rec = logging.LogRecord("jarvis", logging.ERROR, __file__, 1, "failed with key %s", ("sk-abcdefghijklmnopqrstuvwx",), None)
    assert Config._Redact().filter(rec) and "sk-abcdefghijklmnopqrstuvwx" not in rec.getMessage()
