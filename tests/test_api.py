from __future__ import annotations

from pathlib import Path

import pytest
from conftest import snapshot

from cypher import scan, strength
from cypher.gui import api as api_module
from cypher.settings import Settings

GOOD = "correct horse battery staple"


@pytest.fixture
def api(tmp_path, kdf):
    return api_module.Api(Settings(), settings_path=tmp_path / "settings.json", kdf=kdf)


def finish(api) -> dict:
    assert api._job.wait(60)
    return api.job_status()


def test_window_flow_encrypts_then_decrypts(api, photos):
    shown = api.inspect(str(photos))
    assert (shown["kind"], shown["suggested_mode"], shown["modes"]["encrypt"]["count"]) == ("folder", "encrypt", 5)
    assert api.start(shown["path"], "encrypt", GOOD)["ok"]
    result = finish(api)
    assert result["complete"] and result["output"] == shown["modes"]["encrypt"]["output"]

    shown = api.inspect(result["output"])
    assert shown["suggested_mode"] == "decrypt"
    assert api.start(shown["path"], "decrypt", GOOD)["ok"]
    assert snapshot(Path(finish(api)["output"])) == snapshot(photos)


def test_large_input_starts_only_after_the_user_agreed(api, photos, monkeypatch):
    monkeypatch.setattr(scan, "LARGE_BYTES", 1000)
    assert api.start(str(photos), "encrypt", GOOD)["code"] == "large"
    assert api._job is None
    assert api.start(str(photos), "encrypt", GOOD, {"accept_large": True})["ok"]
    finish(api)


def test_weak_password_starts_only_after_the_user_agreed(api, photos):
    assert api.start(str(photos), "encrypt", "short")["code"] == "password"
    assert api.start(str(photos), "encrypt", "short", {"accept_weak": True})["code"] == "password"
    assert api.start(str(photos), "encrypt", "password123")["code"] == "weak"
    assert api._job is None
    assert api.start(str(photos), "encrypt", "password123", {"accept_weak": True})["ok"]
    finish(api)


def test_second_job_is_refused_while_one_runs(api, photos, monkeypatch):
    assert api.start(str(photos), "encrypt", GOOD)["ok"]
    monkeypatch.setattr(type(api._job), "running", True)
    assert api.start(str(photos), "encrypt", GOOD)["code"] == "busy"
    assert api._on_closing() is False, "closing must ask first while files are being written"


def test_password_never_reaches_the_settings_or_the_status(api, photos, tmp_path):
    api.set_theme("joker")
    api.start(str(photos), "encrypt", GOOD)
    assert GOOD not in str(finish(api))
    assert GOOD not in (tmp_path / "settings.json").read_text()
    assert Settings.load(tmp_path / "settings.json").theme == "joker"


def test_page_can_only_call_the_intended_methods(api):
    """pywebview exposes everything public, so a new public name here is a new door into Python."""
    assert {name for name in vars(api_module.Api) if not name.startswith("_")} == {
        "bootstrap", "set_theme", "set_verify", "choose_file", "choose_folder", "inspect", "check_password",
        "generate_password", "start", "job_status", "cancel", "show_result", "stop_and_close",
    }
    assert not [name for name in vars(api) if not name.startswith("_")]


def test_unreadable_settings_fall_back_to_dark(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"theme": "neon", "verify": "maybe"')
    assert Settings.load(path) == Settings(theme="dark", verify=True)
    path.write_text('{"theme": "neon", "verify": false}')
    assert Settings.load(path) == Settings(theme="dark", verify=False)


@pytest.mark.parametrize("password, name, weak", [
    ("P@ssw0rd123!", "", True),
    ("aaaaaaaaaaaaaaa", "", True),
    ("holidayphotos", "holiday_photos", True),
    ("correct horse battery staple", "", False),
    ("x" * 5000, "", True),
])
def test_strength_sees_through_decoration(password, name, weak):
    assert strength.assess(password, name)["weak"] is weak


def test_generated_passwords_are_very_strong():
    assert strength.assess(strength.generate())["score"] == 4
