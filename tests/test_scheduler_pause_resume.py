"""Issue #81: scheduler behaviour around user pause / resume.

  * a run stopped by a pause is recorded 'interrupted' — not a failure
  * resume_source() goes through the schedule, so a resumed scan is recorded
  * "Pause scans" (pause_all / resume_all) pauses running scans and resumes only those

Issue #344 removed every automatic dispatch: runs here are started with trigger_manual or
resume_source.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from src.scheduler.service import DispatchResult, HelloWorkHandler, SchedulerService
from src.scheduler.storage import SchedulerStorage

_DAY = datetime(2026, 9, 18, tzinfo=UTC)


class _Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _service(tmp_path: Path, handler: Any, clock: _Clock, retry_max: int = 0,
             retry_delay_seconds: int = 300) -> tuple[SchedulerService, str]:
    db_path = str(tmp_path / "sched.db")
    storage = SchedulerStorage(db_path)
    storage.init_db()
    storage.upsert_definition({
        "id": "src_daily", "source_id": "src", "label": "Source daily",
        "enabled": True, "startup_policy": "disabled",
        "retry_max": retry_max, "retry_delay_seconds": retry_delay_seconds,
    })
    storage.close()
    return SchedulerService(db_path=db_path, config_dir=str(tmp_path),
                            handlers={"src": handler}, clock=clock), db_path


def _run(service: SchedulerService) -> None:
    """One manual run of the test schedule, waiting for it."""
    assert service.trigger_manual("src_daily") is not None
    service.join_dispatches(timeout=5)


def _executions(db_path: str) -> list[dict[str, Any]]:
    storage = SchedulerStorage(db_path)
    try:
        return list(reversed(storage.list_executions("src_daily")))  # oldest first
    finally:
        storage.close()


def _statuses(db_path: str) -> list[tuple[str, int]]:
    return [(e["status"], e["attempt"]) for e in _executions(db_path)]


class _PausableHandler:
    """A handler whose pause / interrupted-checkpoint flags are set by the test."""

    def __init__(self, *outcomes: str) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0
        self.paused = False
        self.interrupted_checkpoint = False
        # Bumped whenever the test simulates a fresh interruption, so the
        # checkpoint identity changes like a real re-written checkpoint.
        self.checkpoint_version = 0

    def is_running(self) -> bool:
        return False

    def is_paused(self) -> bool:
        return self.paused

    def interrupted_checkpoint_id(self) -> str | None:
        return f"cp-{self.checkpoint_version}" if self.interrupted_checkpoint else None

    def dispatch(self) -> DispatchResult:
        self.calls += 1
        outcome = self.outcomes.pop(0) if self.outcomes else "completed"
        if outcome == "paused":
            self.paused = True
        if outcome in ("completed", "paused", "failed"):
            self.interrupted_checkpoint = False
        return DispatchResult(
            run_ref=str(uuid.uuid4()),
            completed=outcome == "completed",
            paused=outcome == "paused",
        )


def test_paused_run_is_interrupted_not_failed_and_not_retried_until_resumed(tmp_path):
    clock = _Clock(_DAY.replace(hour=8))
    handler = _PausableHandler("paused", "completed")
    service, db = _service(tmp_path, handler, clock, retry_max=0)

    _run(service)
    assert _statuses(db) == [("interrupted", 1)]
    assert "paused by user" in _executions(db)[0]["error"]

    # The pause is resumed: it does not count against retry_max=0.
    clock.now += timedelta(minutes=5)
    assert service.resume_source("src") is not None
    service.join_dispatches(timeout=5)
    assert _statuses(db) == [("interrupted", 1), ("completed", 1)]
    assert _executions(db)[-1]["trigger"] == "resume"
    assert handler.calls == 2


def test_resume_source_without_an_enabled_schedule_returns_none(tmp_path):
    clock = _Clock(_DAY.replace(hour=8))
    service, _db = _service(tmp_path, _PausableHandler(), clock)
    assert service.resume_source("unknown-source") is None


def test_resume_source_while_running_raises(tmp_path):
    clock = _Clock(_DAY.replace(hour=8))
    handler = _PausableHandler()
    handler.is_running = lambda: True  # type: ignore[method-assign]
    service, _db = _service(tmp_path, handler, clock)
    with pytest.raises(RuntimeError):
        service.resume_source("src")


def test_mock_handlers_are_never_read_as_paused(tmp_path):
    clock = _Clock(_DAY.replace(hour=8))
    handler = MagicMock()
    handler.is_running.return_value = False
    handler.dispatch.return_value = DispatchResult(run_ref="r", completed=True)
    service, db = _service(tmp_path, handler, clock)
    _run(service)
    assert _statuses(db) == [("completed", 1)]


@pytest.mark.parametrize("handler_cls", [HelloWorkHandler])
def test_handlers_report_a_pause_stop(handler_cls):
    class _Scanner:
        def run_scan(self) -> str:
            return "scan-1"

        def last_scan_completed(self) -> bool:
            return False

        def last_scan_paused(self) -> bool:
            return True

        def shutdown_requested(self) -> bool:
            return False

        def is_paused(self) -> bool:
            return True

        def interrupted_checkpoint_id(self) -> str | None:
            return None

    handler = handler_cls(scanner=_Scanner())
    assert handler.dispatch() == DispatchResult(run_ref="scan-1", completed=False, paused=True)
    assert handler.is_paused() is True
    assert handler.interrupted_checkpoint_id() is None


# -- "Pause scans" for the whole scheduler (the tray menu; update plan F2.2) -------------------------


class _RunningHandler(_PausableHandler):
    def __init__(self) -> None:
        super().__init__()
        self.running = False
        self.pause_requests = 0

    def is_running(self) -> bool:
        return self.running

    def request_pause(self) -> bool:
        self.pause_requests += 1
        return True


def test_pause_all_stops_dispatching_and_pauses_running_scans_until_resumed(tmp_path):
    clock = _Clock(_DAY.replace(hour=8))
    handler = _RunningHandler()
    service, db = _service(tmp_path, handler, clock)
    handler.running = True
    assert service.pause_all() == ["src"] and handler.pause_requests == 1
    assert service.paused and service.get_status()["paused"] is True
    handler.running = False
    service.join_dispatches(timeout=5)
    assert handler.calls == 0 and _executions(db) == []  # nothing starts on its own

    handler.paused = True                                # the scan stopped at its checkpoint
    assert service.resume_all() == ["src"]               # resumed through its schedule
    service.join_dispatches(timeout=5)
    assert not service.paused and handler.calls == 1
    assert [e["trigger"] for e in _executions(db)] == ["resume"]


def test_resume_all_leaves_a_source_the_user_had_paused_on_its_own(tmp_path):
    clock = _Clock(_DAY.replace(hour=8))
    handler = _RunningHandler()
    handler.paused = True                                # paused before "Pause scans"
    service, db = _service(tmp_path, handler, clock)
    assert service.pause_all() == []                     # not running: nothing for pause_all to pause
    assert service.resume_all() == []                    # so nothing for resume_all to resume
    service.join_dispatches(timeout=5)
    assert handler.calls == 0 and _executions(db) == []


def test_scheduler_pause_routes(tmp_path):
    from fastapi.testclient import TestClient

    from src.api.app import app

    clock = _Clock(_DAY.replace(hour=8))
    service, _db = _service(tmp_path, _RunningHandler(), clock)
    previous = getattr(app.state, "scheduler", None)
    app.state.scheduler = service
    try:
        client = TestClient(app)
        assert client.post("/api/scheduler/pause").json() == {"paused": True, "pausing": []}
        assert client.get("/api/scheduler/status").json()["paused"] is True
        assert client.post("/api/scheduler/resume").json() == {"paused": False, "resumed": []}
        assert client.get("/api/scheduler/status").json()["paused"] is False
    finally:
        app.state.scheduler = previous


def test_collect_route_starts_the_days_scan(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from src.api.app import app
    from src.api.routes import settings

    service, db = _service(tmp_path, _RunningHandler(), _Clock(_DAY.replace(hour=8)))
    monkeypatch.setitem(app.state._state, "scheduler", service)
    client = TestClient(app)
    scans = client.post("/api/scheduler/collect").json()["scans"]
    service.join_dispatches(timeout=5)
    assert [(e["id"], e["trigger"]) for e in _executions(db)] == [(scans["src"], "daily")]
    with settings._cleanup.lock:
        assert client.post("/api/scheduler/collect").status_code == 409
