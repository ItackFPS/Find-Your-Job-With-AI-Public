"""What the shipped config/schedules.yaml starts by itself.

Since issue #344 (owner 2026-12-05: unofficial sources "always on") no user choice gates a source:
the HelloWork scan is ``run_once_per_day`` until the automatic runs are removed (issue #344, push B).
The dashboard's "Scan now" always works.
The main pipeline (``pipeline_daily``, issue #76) is ``when_profile_saved``: it runs
daily only once the user saved their own profile, never on the example profile.

Uses a temporary database and a copy of the real file; no data/ is touched.
"""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import yaml

SHIPPED = Path("config/schedules.yaml")


class _RecordingHandler:
    def __init__(self) -> None:
        self.dispatch_calls: list[str] = []

    def is_running(self) -> bool:
        return False

    def dispatch(self):
        from src.scheduler.service import DispatchResult

        ref = str(uuid.uuid4())
        self.dispatch_calls.append(ref)
        return DispatchResult(run_ref=ref, completed=True)


def _entries() -> list[dict]:
    return (yaml.safe_load(SHIPPED.read_text(encoding="utf-8")) or {}).get("schedules") or []


def test_only_the_hellowork_scan_runs_without_a_saved_profile() -> None:
    entries = _entries()
    assert {e["id"] for e in entries} >= {"hellowork_daily"}
    for entry in entries:
        if entry.get("enabled", True):
            expected = ("run_once_per_day",) if entry["id"] == "hellowork_daily" else (
                "disabled", "when_profile_saved")
            assert entry.get("startup_policy") in expected, entry["id"]


def test_startup_and_rollover_ticks_scan_hellowork_once(tmp_path: Path) -> None:
    from src.scheduler.service import SchedulerService

    shutil.copy(SHIPPED, tmp_path / "schedules.yaml")
    handlers = {"hellowork": _RecordingHandler()}
    svc = SchedulerService(
        db_path=str(tmp_path / "scheduler.db"), config_dir=str(tmp_path), handlers=handlers,
    )
    from src.scheduler.storage import SchedulerStorage

    storage = SchedulerStorage(str(tmp_path / "scheduler.db"))
    storage.init_db()
    storage.seed_from_yaml(tmp_path / "schedules.yaml")
    storage.close()

    svc._tick(is_startup=True)
    svc._tick(is_startup=False)            # same day: no second run
    svc.join_dispatches(timeout=5)

    assert len(handlers["hellowork"].dispatch_calls) == 1


def test_manual_trigger_still_dispatches(tmp_path: Path) -> None:
    from src.scheduler.service import SchedulerService
    from src.scheduler.storage import SchedulerStorage

    shutil.copy(SHIPPED, tmp_path / "schedules.yaml")
    handler = _RecordingHandler()
    svc = SchedulerService(
        db_path=str(tmp_path / "scheduler.db"), config_dir=str(tmp_path),
        handlers={"hellowork": handler},
    )
    storage = SchedulerStorage(str(tmp_path / "scheduler.db"))
    storage.init_db()
    storage.seed_from_yaml(tmp_path / "schedules.yaml")
    storage.close()

    assert svc.trigger_manual("hellowork_daily") is not None
    svc.join_dispatches(timeout=5)
    assert len(handler.dispatch_calls) == 1
