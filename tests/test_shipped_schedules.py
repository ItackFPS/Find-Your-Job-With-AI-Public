"""What the shipped config/schedules.yaml starts by itself: nothing.

Issue #344 (owner Q9, "Manual searches only"): no schedule runs on its own, not even with a saved
profile. Both shipped entries are ``startup_policy: disabled`` and stay enabled, so a manual
trigger (a search, the scan that follows it) still dispatches.

Uses a temporary database and a copy of the real file; no data/ is touched.
"""

from __future__ import annotations

import shutil
import threading
import time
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


def test_both_shipped_schedules_are_manual_only() -> None:
    entries = {e["id"]: e for e in _entries()}
    assert set(entries) == {"pipeline_daily", "hellowork_daily"}
    for entry in entries.values():
        assert entry.get("startup_policy") == "disabled", entry["id"]
        assert entry.get("enabled") is True, entry["id"]


def test_no_schedule_runs_on_its_own(tmp_path: Path) -> None:
    """Started with the shipped file and a saved profile, the scheduler starts no thread and
    dispatches nothing, however long the app stays open."""
    from datetime import UTC, datetime, timedelta

    from src.scheduler.service import PIPELINE_SOURCE_ID, SchedulerService
    from src.scheduler.storage import SchedulerStorage

    shutil.copy(SHIPPED, tmp_path / "schedules.yaml")
    (tmp_path / "profile.local.yaml").write_text("profile: {}\n", encoding="utf-8")  # a saved profile
    now = [datetime(2026, 12, 7, 9, 0, tzinfo=UTC)]
    handlers = {"hellowork": _RecordingHandler(), PIPELINE_SOURCE_ID: _RecordingHandler()}
    svc = SchedulerService(db_path=str(tmp_path / "scheduler.db"), config_dir=str(tmp_path),
                           handlers=handlers, clock=lambda: now[0])
    before = {t.name for t in threading.enumerate()}
    svc.start()
    try:
        for _day in range(4):                       # several days with the app open
            time.sleep(0.3)
            now[0] += timedelta(days=1)
        svc.join_dispatches(timeout=5)
        started = {t.name for t in threading.enumerate()} - before
        assert not any(name.startswith("scheduler") for name in started), started
    finally:
        svc.stop()

    assert all(h.dispatch_calls == [] for h in handlers.values())
    storage = SchedulerStorage(str(tmp_path / "scheduler.db"))
    try:
        assert storage.list_executions() == []
    finally:
        storage.close()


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
