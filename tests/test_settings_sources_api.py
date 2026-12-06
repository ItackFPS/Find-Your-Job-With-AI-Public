"""Issue #82: the API behind Settings › Sources and background.

* Settings › Sources is gone (issue #344, ADR 0037): ``GET /api/sources/overview`` and
  ``PUT /api/sources/{name}/choice`` answer 404; the breaker routes stay.
* ``GET /api/scheduler/status`` says, per schedule, whether it runs daily, whether
  today's run is still due, and when the next one is.

Temporary databases, config directories and settings files only.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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


# ---------------------------------------------------------------------------
# Scheduler status: daily, due, next run
# ---------------------------------------------------------------------------

class _Handler:
    def is_running(self) -> bool:
        return False

    def dispatch(self):
        from src.scheduler.service import DispatchResult

        return DispatchResult(run_ref=str(uuid.uuid4()), completed=True)


def test_status_says_when_the_next_run_is(tmp_path: Path) -> None:
    from src.scheduler.service import SchedulerService
    from src.scheduler.storage import SchedulerStorage

    (tmp_path / "schedules.yaml").write_text(
        """schedules:
  - id: scan_daily
    source_id: scan
    label: A scan
    enabled: true
    startup_policy: run_once_per_day
    retry_max: 0
    retry_delay_seconds: 300
  - id: manual_only
    source_id: scan
    label: Manual
    enabled: true
    startup_policy: disabled
    retry_max: 0
    retry_delay_seconds: 300
""",
        encoding="utf-8",
    )
    now = datetime(2026, 10, 30, 9, 0, tzinfo=UTC)                  # 10:00 in Paris
    clock = lambda: now  # noqa: E731
    storage = SchedulerStorage(str(tmp_path / "s.db"), clock=clock)
    storage.init_db()
    storage.seed_from_yaml(tmp_path / "schedules.yaml")
    storage.close()
    settings = {"enabled": True, "daily_time": "08:00"}
    svc = SchedulerService(
        db_path=str(tmp_path / "s.db"), config_dir=str(tmp_path), handlers={"scan": _Handler()},
        clock=clock, background=lambda: settings, tz=ZoneInfo("Europe/Paris"),
    )

    def by_id() -> dict[str, dict]:
        return {s["id"]: s for s in svc.get_status()["schedules"]}

    assert (by_id()["scan_daily"]["daily"], by_id()["scan_daily"]["due"]) == (True, True)
    assert by_id()["manual_only"]["daily"] is False

    svc.trigger_manual("scan_daily")
    svc.join_dispatches(timeout=5)
    row = by_id()["scan_daily"]
    assert row["due"] is False
    assert row["next_run_at"] == "2026-10-31T07:00:00+00:00"       # 08:00 Paris, winter time
    assert svc.get_status()["background"] == settings

    settings["enabled"] = False
    assert by_id()["scan_daily"]["daily"] is False
