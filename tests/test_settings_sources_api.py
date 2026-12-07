"""Issue #82: the API behind Settings › Sources and background.

* Settings › Sources is gone (issue #344, ADR 0037): ``GET /api/sources/overview`` and
  ``PUT /api/sources/{name}/choice`` answer 404; the breaker routes stay.
* The background settings are gone with every automatic run (issue #344, owner Q9):
  ``/api/settings/background`` answers 404.

Temporary databases, config directories and settings files only.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SOURCES_YAML = """sources:
  - name: france-travail-web
    type: france_travail_web
    active: true
  - name: workingnomads
    type: workingnomads
    active: true
  - name: arbetsformedlingen
    type: arbetsformedlingen
    active: false
  - name: indeed
    type: indeed
    active: true
  - name: hellowork
    type: hellowork
    active: false
"""


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from src.api.app import app
    from src.pipeline import circuit_breaker
    from src.storage.runs import RunStorage

    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "sources.yaml").write_text(SOURCES_YAML, encoding="utf-8")
    db_path = str(tmp_path / "jobs.db")

    rs = RunStorage(db_path=db_path)
    rs.init_db()
    run_id = str(uuid.uuid4())
    rs.create_run(run_id)
    rs.complete_run(run_id, {"by_source": {
        "france-travail-web": {"collected": 40, "accepted": 12, "errors": 0, "status": "completed",
                               "access_class": "public_page"},
        "workingnomads": {"collected": 0, "accepted": 0, "errors": 1, "status": "failed",
                     "reason": "The site did not answer"},
    }})
    rs.close()
    state = circuit_breaker.BreakerState(
        source="workingnomads", consecutive_failures=3, trips=1,
        paused_until=datetime.now(UTC) + timedelta(hours=2),
        last_failure_reason="timeout", last_failure_at=datetime.now(UTC),
    )
    circuit_breaker.save_states(db_path, [state])

    for key, value in {
        "db_path": db_path,
        "config_dir": str(config_dir),
        "settings_path": str(tmp_path / "settings.json"),
        "hellowork_scanner": object(),
    }.items():
        monkeypatch.setitem(app.state._state, key, value)
    return TestClient(app)          # no lifespan: only the routes under test


def test_sources_overview_and_choice_routes_are_gone(client: TestClient) -> None:
    assert client.get("/api/sources/overview").status_code == 404
    assert client.put("/api/sources/indeed/choice", json={"enabled": False}).status_code in (404, 405)
    breakers = client.get("/api/sources/breakers")
    assert breakers.status_code == 200
    assert [row["source"] for row in breakers.json()] == ["workingnomads"]
    assert client.post("/api/sources/workingnomads/breaker/reset").json()["paused"] is False


def test_settings_background_route_is_gone(client: TestClient) -> None:
    assert client.get("/api/settings/background").status_code == 404
    assert client.put("/api/settings/background", json={"enabled": False}).status_code in (404, 405)


def test_settings_autostart_route_is_gone(client: TestClient) -> None:
    """Issue #344 (owner Q9): the app never starts with Windows, so Settings cannot turn it on."""
    assert client.get("/api/settings/autostart").status_code == 404
    assert client.put("/api/settings/autostart", json={"enabled": True}).status_code in (404, 405)
