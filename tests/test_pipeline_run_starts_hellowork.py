"""POST /api/pipeline/run chains the HelloWork scan after the user's search (issue #344).

Owner, Q12 refined: one click runs the user's search; when it ends, whatever its outcome,
the HelloWork scan starts; the scan's completion starts the follow-up search. The route
itself is unchanged: it adopts the run, and the scheduler chains the scan.
"""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.scheduler.service import DispatchResult, SchedulerService


class _Runner:
    """The app's PipelineRunner stand-in: start_run returns at once, the run never blocks."""

    def __init__(self) -> None:
        self.started: list[str] = []

    def is_running(self) -> bool:
        return False

    def start_run(self, use_ai: bool = False) -> str:
        run_id = str(uuid.uuid4())
        self.started.append(run_id)
        return run_id


class _Pipeline:
    def __init__(self) -> None:
        self.release = threading.Event()

    def is_running(self) -> bool:
        return False

    def wait(self, run_id: str) -> DispatchResult:
        assert self.release.wait(5)
        return DispatchResult(run_ref=run_id, completed=True)

    def dispatch(self) -> DispatchResult:
        return DispatchResult(run_ref=str(uuid.uuid4()), completed=True)


class _Scan:
    def __init__(self) -> None:
        self.scanned = threading.Event()
        self.calls = 0

    def is_running(self) -> bool:
        return False

    def dispatch(self) -> DispatchResult:
        self.calls += 1
        self.scanned.set()
        return DispatchResult(run_ref=str(uuid.uuid4()), completed=True)


def _scheduler(tmp_path: Path, pipeline: _Pipeline, scan: _Scan) -> SchedulerService:
    config = tmp_path / "sched_config"
    config.mkdir()
    (config / "schedules.yaml").write_text(
        "schedules:\n"
        "  - id: pipeline_daily\n    source_id: pipeline\n    label: Search\n    enabled: true\n"
        "    startup_policy: disabled\n    retry_max: 1\n    retry_delay_seconds: 1800\n"
        "  - id: hellowork_daily\n    source_id: hellowork\n    label: HelloWork scan\n"
        "    enabled: true\n    startup_policy: disabled\n    retry_max: 0\n"
        "    retry_delay_seconds: 300\n",
        encoding="utf-8",
    )
    svc = SchedulerService(
        db_path=str(tmp_path / "scheduler.db"), config_dir=str(config),
        handlers={"pipeline": pipeline, "hellowork": scan}, pipeline_runner=None,
    )
    svc.start()
    return svc


def _join_all(svc: SchedulerService) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        svc.join_dispatches(timeout=5)
        if not any(t.is_alive() for t in svc._dispatch_threads):
            return
    raise AssertionError("dispatch threads still alive")


def test_run_now_chains_the_hellowork_scan_after_the_search(
    isolated_app, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline, scan = _Pipeline(), _Scan()
    svc = _scheduler(tmp_path, pipeline, scan)
    runner = _Runner()
    monkeypatch.setitem(isolated_app.state._state, "runner", runner)
    monkeypatch.setitem(isolated_app.state._state, "scheduler", svc)

    response = TestClient(isolated_app).post("/api/pipeline/run")

    assert response.status_code == 202
    assert response.json()["run_id"] == runner.started[0]
    time.sleep(0.2)
    assert scan.calls == 0                       # the search is still running
    pipeline.release.set()
    assert scan.scanned.wait(5)
    _join_all(svc)
    assert scan.calls == 1


def test_a_failing_chain_never_changes_the_runs_response(
    isolated_app, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline, scan = _Pipeline(), _Scan()
    svc = _scheduler(tmp_path, pipeline, scan)

    def broken() -> dict[str, str]:
        raise RuntimeError("chain broken")

    monkeypatch.setattr(svc, "start_scans_with_search", broken)
    runner = _Runner()
    monkeypatch.setitem(isolated_app.state._state, "runner", runner)
    monkeypatch.setitem(isolated_app.state._state, "scheduler", svc)
    pipeline.release.set()

    response = TestClient(isolated_app).post("/api/pipeline/run")
    _join_all(svc)

    assert response.status_code == 202
    assert response.json()["run_id"] == runner.started[0]
    assert scan.calls == 0
