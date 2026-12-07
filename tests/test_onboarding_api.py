"""M3: the first-run setup is resumable, and an upgraded install is not sent through it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.config_files import local_config_path


@pytest.fixture
def client(tmp_path: Path, isolated_app, monkeypatch) -> TestClient:
    (tmp_path / "config").mkdir()
    monkeypatch.setitem(isolated_app.state._state, "config_dir", str(tmp_path / "config"))
    monkeypatch.setitem(isolated_app.state._state, "settings_path", str(tmp_path / "settings.json"))
    return TestClient(isolated_app)


def _saved_profile(tmp_path: Path) -> None:
    local_config_path(tmp_path / "config", "profile.yaml").write_text("target_domains: []\n", encoding="utf-8")


def test_a_fresh_install_needs_the_setup(client):
    assert client.get("/api/settings/onboarding").json() == {
        "started": False, "step": 0, "completed": False, "profile_saved": False}


def test_an_upgraded_install_with_a_profile_does_not(client, tmp_path):
    _saved_profile(tmp_path)
    assert client.get("/api/settings/onboarding").json()["completed"] is True


def test_the_step_survives_a_restart(client):
    assert client.put("/api/settings/onboarding", json={"step": 2}).json()["step"] == 2
    assert client.get("/api/settings/onboarding").json() == {
        "started": True, "step": 2, "completed": False, "profile_saved": False}


def test_saving_the_profile_during_the_setup_does_not_end_it(client, tmp_path):
    client.put("/api/settings/onboarding", json={"step": 1})
    _saved_profile(tmp_path)
    assert client.get("/api/settings/onboarding").json()["completed"] is False


def test_it_can_be_completed(client):
    client.put("/api/settings/onboarding", json={"step": 2})
    assert client.put("/api/settings/onboarding", json={"completed": True}).json() == {
        "started": True, "step": 2, "completed": True, "profile_saved": False}


def test_an_old_stored_step_is_clamped_to_the_last_step(client, tmp_path):
    """Issue #344 removed the Sources and Rapprochement steps (owner 2026-12-05/06): a step stored by
    the six-step wizard (4 background, 5 done), or by the four-step one (2 background, 3 done), reads
    as the last step, never as the first. Issue #344 also removed the daily-search step (owner Q9)."""
    import json

    for old in (2, 3, 4, 5, 99):
        (tmp_path / "settings.json").write_text(
            json.dumps({"onboarding": {"step": old, "completed": False}}), encoding="utf-8")
        assert client.get("/api/settings/onboarding").json()["step"] == 2, old
    for bad in (-1, True, "2"):
        (tmp_path / "settings.json").write_text(
            json.dumps({"onboarding": {"step": bad, "completed": False}}), encoding="utf-8")
        assert client.get("/api/settings/onboarding").json()["step"] == 0, bad


@pytest.mark.parametrize("body", [{"step": -1}, {"step": 3}, {"step": True}, {"step": "2"},
                                  {"completed": "yes"}, {"completed": 1}])
def test_invalid_values_are_refused(client, body):
    assert client.put("/api/settings/onboarding", json=body).status_code == 422
    assert client.get("/api/settings/onboarding").json()["started"] is False


def test_other_settings_are_kept(client, tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"background": {"daily_time": "09:30"}}), encoding="utf-8")
    client.put("/api/settings/onboarding", json={"step": 2})
    assert json.loads(settings.read_text(encoding="utf-8"))["background"]["daily_time"] == "09:30"


def test_opening_the_setup_on_an_install_already_set_up_keeps_it_finished(client, tmp_path):
    """Issue #345 F6 (owner 2026-12-07: "/welcome harmless"): an install with a saved profile and no
    stored setup state counts as set up; opening /welcome stores its first step, and that must not
    turn the setup back into unfinished (the app would then send every page to /welcome)."""
    _saved_profile(tmp_path)
    assert client.put("/api/settings/onboarding", json={"step": 0}).json()["completed"] is True
    assert client.put("/api/settings/onboarding", json={"step": 2}).json()["completed"] is True
    assert client.get("/api/settings/onboarding").json() == {
        "started": True, "step": 2, "completed": True, "profile_saved": True}
