"""Tests for the generic scheduler service.

Covers:
- SchedulerStorage CRUD and schema initialization
- Startup policy (run_once_per_day)
- Duplicate execution prevention (try_reserve_execution)
- Stale execution recovery
- Disabled schedule is skipped
- SchedulerService dispatches the correct handler
- Handler already-running protection
- Manual trigger
- YAML seeding

All tests use temporary SQLite databases (no real data is touched).
"""

from __future__ import annotations

import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from src.scheduler.service import (
    PIPELINE_SOURCE_ID,
    DispatchResult,
    PipelineHandler,
    SchedulerService,
)
from src.scheduler.storage import SchedulerStorage
from src.storage.runs import RunStorage


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_db(tmp_path: Path) -> str:
    return str(tmp_path / "test_scheduler.db")


@pytest.fixture
def storage(tmp_db: str):
    from src.scheduler.storage import SchedulerStorage
    s = SchedulerStorage(db_path=tmp_db)
    s.init_db()
    yield s
    s.close()


def _make_definition(
    definition_id: str = "test_daily",
    source_id: str = "test_source",
    enabled: bool = True,
    startup_policy: str = "run_once_per_day",
) -> dict[str, Any]:
    return {
        "id": definition_id,
        "source_id": source_id,
        "label": f"Test schedule {definition_id}",
        "enabled": enabled,
        "startup_policy": startup_policy,
        "retry_max": 0,
        "retry_delay_seconds": 300,
    }


# ---------------------------------------------------------------------------
# SchedulerStorage — schema and CRUD
# ---------------------------------------------------------------------------

class TestSchedulerStorage:
    def test_init_db_creates_tables(self, tmp_db: str) -> None:
        from src.scheduler.storage import SchedulerStorage
        s = SchedulerStorage(db_path=tmp_db)
        s.init_db()
        conn = s._get_conn()
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert "schedule_definitions" in tables
        assert "schedule_executions" in tables
        s.close()

    def test_init_db_is_idempotent(self, tmp_db: str) -> None:
        from src.scheduler.storage import SchedulerStorage
        s = SchedulerStorage(db_path=tmp_db)
        s.init_db()
        s.init_db()  # second call must not raise
        s.close()

    def test_upsert_definition_inserts(self, storage) -> None:
        storage.upsert_definition(_make_definition("hw_daily", "hellowork"))
        defs = storage.get_enabled_definitions()
        assert len(defs) == 1
        assert defs[0].id == "hw_daily"
        assert defs[0].source_id == "hellowork"

    def test_upsert_definition_updates(self, storage) -> None:
        storage.upsert_definition(_make_definition("hw_daily", "hellowork", enabled=True))
        storage.upsert_definition({**_make_definition("hw_daily", "hellowork"), "enabled": False})
        defs = storage.list_all_definitions()
        assert len(defs) == 1
        assert defs[0].enabled is False

    def test_disabled_definition_excluded_from_enabled(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1", enabled=True))
        storage.upsert_definition(_make_definition("d2", enabled=False))
        enabled = storage.get_enabled_definitions()
        assert len(enabled) == 1
        assert enabled[0].id == "d1"

    def test_get_definition_missing_returns_none(self, storage) -> None:
        assert storage.get_definition("nonexistent") is None

    def test_get_definition_found(self, storage) -> None:
        storage.upsert_definition(_make_definition("x"))
        defn = storage.get_definition("x")
        assert defn is not None
        assert defn.id == "x"

    def test_seed_from_yaml(self, tmp_db: str, tmp_path: Path) -> None:
        from src.scheduler.storage import SchedulerStorage

        yaml_file = tmp_path / "schedules.yaml"
        yaml_file.write_text(
            "schedules:\n"
            "  - id: test_src\n"
            "    source_id: mysource\n"
            "    label: My source\n"
            "    enabled: true\n"
            "    startup_policy: run_once_per_day\n"
            "    retry_max: 0\n"
            "    retry_delay_seconds: 300\n"
        )
        s = SchedulerStorage(db_path=tmp_db)
        s.init_db()
        count = s.seed_from_yaml(yaml_file)
        assert count == 1
        defs = s.get_enabled_definitions()
        assert len(defs) == 1
        assert defs[0].source_id == "mysource"
        s.close()

    def test_seed_missing_file_returns_zero(self, tmp_db: str, tmp_path: Path) -> None:
        from src.scheduler.storage import SchedulerStorage
        s = SchedulerStorage(db_path=tmp_db)
        s.init_db()
        count = s.seed_from_yaml(tmp_path / "nonexistent.yaml")
        assert count == 0
        s.close()


# ---------------------------------------------------------------------------
# SchedulerStorage — execution records
# ---------------------------------------------------------------------------

class TestSchedulerStorageExecutions:
    def _insert_execution(
        self,
        storage,
        definition_id: str,
        status: str,
        started_at: datetime,
        finished_at: datetime | None = None,
        run_ref: str | None = None,
    ) -> str:
        exec_id = str(uuid.uuid4())
        conn = storage._get_conn()
        conn.execute(
            """INSERT INTO schedule_executions
               (id, definition_id, trigger, status, attempt, started_at, finished_at, run_ref)
               VALUES (?, ?, 'startup', ?, 1, ?, ?, ?)""",
            (
                exec_id,
                definition_id,
                status,
                started_at.isoformat(),
                finished_at.isoformat() if finished_at else None,
                run_ref,
            ),
        )
        return exec_id

    def test_get_last_completed_no_executions(self, storage) -> None:
        assert storage.get_last_completed_execution("x") is None

    def test_get_last_completed_returns_most_recent(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        now = datetime.now(UTC)
        self._insert_execution(storage, "d1", "completed", now - timedelta(hours=2))
        self._insert_execution(storage, "d1", "completed", now - timedelta(hours=1))
        result = storage.get_last_completed_execution("d1")
        assert result is not None
        # Most recent should be within the last 2 hours
        started = datetime.fromisoformat(result["started_at"])
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        assert abs((started - now).total_seconds()) < 7200

    def test_get_last_completed_since_filters(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        now = datetime.now(UTC)
        yesterday = now - timedelta(days=1)
        self._insert_execution(storage, "d1", "completed", yesterday)
        # Nothing since today's midnight
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        result = storage.get_last_completed_execution("d1", since=today_start)
        assert result is None

    def test_get_last_completed_since_finds_today(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        now = datetime.now(UTC)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        # Use today_start + 30 min so the record is always within today,
        # regardless of what hour the test runs (avoids midnight flakiness).
        self._insert_execution(storage, "d1", "completed", today_start + timedelta(minutes=30))
        result = storage.get_last_completed_execution("d1", since=today_start)
        assert result is not None

    def test_failed_execution_not_returned_as_completed(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        now = datetime.now(UTC)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        self._insert_execution(storage, "d1", "failed", now - timedelta(minutes=30))
        result = storage.get_last_completed_execution("d1", since=today_start)
        assert result is None  # failed != completed

    def test_complete_execution(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        now = datetime.now(UTC)
        exec_id = str(uuid.uuid4())
        conn = storage._get_conn()
        conn.execute(
            """INSERT INTO schedule_executions
               (id, definition_id, trigger, status, attempt, started_at)
               VALUES (?, 'd1', 'startup', 'running', 1, ?)""",
            (exec_id, now.isoformat()),
        )
        storage.complete_execution(exec_id, run_ref="scan-abc", duration=42.5)
        row = conn.execute(
            "SELECT * FROM schedule_executions WHERE id = ?", (exec_id,)
        ).fetchone()
        assert row["status"] == "completed"
        assert row["run_ref"] == "scan-abc"
        assert row["duration_seconds"] == pytest.approx(42.5)
        assert row["finished_at"] is not None

    def test_fail_execution(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        now = datetime.now(UTC)
        exec_id = str(uuid.uuid4())
        conn = storage._get_conn()
        conn.execute(
            """INSERT INTO schedule_executions
               (id, definition_id, trigger, status, attempt, started_at)
               VALUES (?, 'd1', 'startup', 'running', 1, ?)""",
            (exec_id, now.isoformat()),
        )
        storage.fail_execution(exec_id, error="Connection refused", duration=5.1)
        row = conn.execute(
            "SELECT * FROM schedule_executions WHERE id = ?", (exec_id,)
        ).fetchone()
        assert row["status"] == "failed"
        assert "Connection refused" in row["error"]
        assert row["finished_at"] is not None


# ---------------------------------------------------------------------------
# try_reserve_execution — atomic duplicate prevention
# ---------------------------------------------------------------------------

class TestTryReserveExecution:
    def test_first_reservation_succeeds(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        exec_id = storage.try_reserve_execution("d1", trigger="startup")
        assert exec_id is not None

    def test_second_reservation_blocked_by_running(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        exec_id1 = storage.try_reserve_execution("d1", trigger="startup")
        assert exec_id1 is not None
        # Second reservation must fail: a running execution already exists
        exec_id2 = storage.try_reserve_execution("d1", trigger="startup")
        assert exec_id2 is None

    def test_reservation_after_completion_succeeds(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        exec_id1 = storage.try_reserve_execution("d1", trigger="startup")
        assert exec_id1 is not None
        storage.complete_execution(exec_id1)
        # completed row no longer blocks; but run_once_per_day guard still applies
        # (no_completed_since not passed here → pure running check)
        exec_id2 = storage.try_reserve_execution("d1", trigger="scheduled", no_completed_since=None)
        assert exec_id2 is not None

    def test_run_once_per_day_blocks_after_completion_today(self, storage) -> None:
        storage.upsert_definition(_make_definition("d1"))
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)

        exec_id1 = storage.try_reserve_execution(
            "d1", trigger="startup", no_completed_since=today_start
        )
        assert exec_id1 is not None
        storage.complete_execution(exec_id1)

        # Same day: try_reserve with today guard must fail
        exec_id2 = storage.try_reserve_execution(
            "d1", trigger="scheduled", no_completed_since=today_start
        )
        assert exec_id2 is None

    def test_run_once_per_day_allows_after_yesterday(self, storage) -> None:
        """If the last completion was yesterday, a new reservation for today is allowed."""
        storage.upsert_definition(_make_definition("d1"))
        yesterday_start = (
            datetime.now(UTC) - timedelta(days=1)
        ).replace(hour=0, minute=0, second=0, microsecond=0)
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)

        # Insert a completed execution from yesterday
        exec_id_old = str(uuid.uuid4())
        conn = storage._get_conn()
        conn.execute(
            """INSERT INTO schedule_executions
               (id, definition_id, trigger, status, attempt, started_at, finished_at)
               VALUES (?, 'd1', 'startup', 'completed', 1, ?, ?)""",
            (
                exec_id_old,
                (yesterday_start + timedelta(hours=9)).isoformat(),
                (yesterday_start + timedelta(hours=9, minutes=5)).isoformat(),
            ),
        )

        # Today: try_reserve with today guard must succeed
        exec_id_today = storage.try_reserve_execution(
            "d1", trigger="startup", no_completed_since=today_start
        )
        assert exec_id_today is not None

    def test_stale_running_execution_does_not_block_reservation(self, storage) -> None:
        """A 'running' row older than _STALE_HOURS is ignored (treated as crashed)."""
        from src.scheduler.storage import _STALE_HOURS
        storage.upsert_definition(_make_definition("d1"))

        # Insert a stale running execution (started 5 hours ago)
        stale_id = str(uuid.uuid4())
        stale_time = (datetime.now(UTC) - timedelta(hours=_STALE_HOURS + 1)).isoformat()
        conn = storage._get_conn()
        conn.execute(
            """INSERT INTO schedule_executions
               (id, definition_id, trigger, status, attempt, started_at)
               VALUES (?, 'd1', 'startup', 'running', 1, ?)""",
            (stale_id, stale_time),
        )

        # A new reservation should succeed because the running row is stale
        exec_id = storage.try_reserve_execution("d1", trigger="startup")
        assert exec_id is not None


# ---------------------------------------------------------------------------
# Stale execution recovery
# ---------------------------------------------------------------------------

class TestStaleRecovery:
    def test_recover_stale_marks_as_interrupted(self, storage) -> None:
        """A dead process's execution is 'interrupted' (resumable, not counted
        against retry_max), no longer 'failed' (issue #68)."""
        from src.scheduler.storage import _STALE_HOURS
        storage.upsert_definition(_make_definition("d1"))

        # Insert a stale running execution
        stale_id = str(uuid.uuid4())
        stale_time = (datetime.now(UTC) - timedelta(hours=_STALE_HOURS + 1)).isoformat()
        conn = storage._get_conn()
        conn.execute(
            """INSERT INTO schedule_executions
               (id, definition_id, trigger, status, attempt, started_at)
               VALUES (?, 'd1', 'startup', 'running', 1, ?)""",
            (stale_id, stale_time),
        )

        count = storage.recover_stale_executions()
        assert count == 1

        row = conn.execute(
            "SELECT status, error FROM schedule_executions WHERE id = ?", (stale_id,)
        ).fetchone()
        assert row["status"] == "interrupted"
        assert "interrupted" in row["error"].lower()

    def test_recent_running_is_recovered(self, storage) -> None:
        """recover_stale_executions recovers ALL running rows, regardless of age.

        A recent execution (30 min old) still belongs to a dead process —
        at startup no execution from this process can be running yet.
        """
        storage.upsert_definition(_make_definition("d1"))

        # Insert a recent running execution (30 minutes ago)
        recent_id = str(uuid.uuid4())
        recent_time = (datetime.now(UTC) - timedelta(minutes=30)).isoformat()
        conn = storage._get_conn()
        conn.execute(
            """INSERT INTO schedule_executions
               (id, definition_id, trigger, status, attempt, started_at)
               VALUES (?, 'd1', 'startup', 'running', 1, ?)""",
            (recent_id, recent_time),
        )

        count = storage.recover_stale_executions()
        assert count == 1  # recovered regardless of age

        row = conn.execute(
            "SELECT status, error FROM schedule_executions WHERE id = ?", (recent_id,)
        ).fetchone()
        assert row["status"] == "interrupted"
        assert "interrupted" in row["error"].lower()


# ---------------------------------------------------------------------------
# SchedulerService — startup policy integration
# ---------------------------------------------------------------------------

class _FakeHandler:
    """Test double for a source handler."""

    def __init__(self, completed: bool = True) -> None:
        self.dispatch_calls: list[str] = []
        self._running = False
        self._completed = completed

    def is_running(self) -> bool:
        return self._running

    def dispatch(self):
        from src.scheduler.service import DispatchResult
        scan_id = str(uuid.uuid4())
        self.dispatch_calls.append(scan_id)
        return DispatchResult(run_ref=scan_id, completed=self._completed)


class TestSchedulerService:
    def _build_service(
        self,
        tmp_db: str,
        config_dir: str,
        handler: _FakeHandler,
    ):
        from src.scheduler.service import SchedulerService
        return SchedulerService(
            db_path=tmp_db,
            config_dir=config_dir,
            handlers={"test_source": handler},
        )

    def _write_schedules_yaml(self, config_dir: Path, enabled: bool = True) -> None:
        (config_dir / "schedules.yaml").write_text(
            f"schedules:\n"
            f"  - id: test_daily\n"
            f"    source_id: test_source\n"
            f"    label: Test\n"
            f"    enabled: {'true' if enabled else 'false'}\n"
            f"    startup_policy: run_once_per_day\n"
            f"    retry_max: 0\n"
            f"    retry_delay_seconds: 300\n"
        )

    def test_disabled_schedule_never_dispatches(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        self._write_schedules_yaml(tmp_path, enabled=False)
        handler = _FakeHandler()
        svc = self._build_service(tmp_db, str(tmp_path), handler)
        svc.start()
        with pytest.raises(ValueError):
            svc.trigger_manual("test_daily")
        svc.stop()
        assert len(handler.dispatch_calls) == 0

    def test_handler_already_running_blocks_dispatch(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        self._write_schedules_yaml(tmp_path)
        handler = _FakeHandler()
        handler._running = True  # simulate already running
        svc = self._build_service(tmp_db, str(tmp_path), handler)
        svc.start()
        with pytest.raises(RuntimeError):
            svc.trigger_manual("test_daily")
        svc.stop()
        assert len(handler.dispatch_calls) == 0

    def test_no_handler_registered_does_not_crash(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        """If no handler is registered for a source_id, the service skips gracefully."""
        self._write_schedules_yaml(tmp_path)
        # Pass empty handlers dict — no handler for 'test_source'
        from src.scheduler.service import SchedulerService
        svc = SchedulerService(db_path=tmp_db, config_dir=str(tmp_path), handlers={})
        svc.start()
        with pytest.raises(ValueError):
            svc.trigger_manual("test_daily")
        svc.stop()
        # No crash, no execution
        from src.scheduler.storage import SchedulerStorage
        storage = SchedulerStorage(db_path=tmp_db)
        storage.init_db()
        assert storage.list_executions("test_daily") == []
        storage.close()

    def test_dispatch_records_completion(self, tmp_db: str, tmp_path: Path) -> None:
        """After dispatch, the execution row is marked 'completed'."""
        self._write_schedules_yaml(tmp_path)
        handler = _FakeHandler()
        svc = self._build_service(tmp_db, str(tmp_path), handler)
        svc.start()
        assert svc.trigger_manual("test_daily") is not None
        svc.join_dispatches(timeout=5)
        svc.stop()

        from src.scheduler.storage import SchedulerStorage
        storage = SchedulerStorage(db_path=tmp_db)
        storage.init_db()
        execs = storage.list_executions("test_daily")
        storage.close()

        assert len(execs) >= 1
        assert execs[0]["status"] == "completed"
        assert execs[0]["trigger"] == "manual"
        assert execs[0]["run_ref"] is not None  # handler.dispatch() returned a scan_id

    def test_dispatch_records_failure(self, tmp_db: str, tmp_path: Path) -> None:
        """If dispatch() raises, the execution row is marked 'failed'."""
        self._write_schedules_yaml(tmp_path)

        class FailingHandler:
            def is_running(self) -> bool:
                return False
            def dispatch(self) -> str:
                raise RuntimeError("HelloWork returned 429")

        from src.scheduler.service import SchedulerService
        svc = SchedulerService(
            db_path=tmp_db, config_dir=str(tmp_path), handlers={"test_source": FailingHandler()}
        )
        svc.start()
        assert svc.trigger_manual("test_daily") is not None
        svc.join_dispatches(timeout=5)
        svc.stop()

        from src.scheduler.storage import SchedulerStorage
        storage = SchedulerStorage(db_path=tmp_db)
        storage.init_db()
        execs = storage.list_executions("test_daily")
        storage.close()

        assert len(execs) == 1
        assert execs[0]["status"] == "failed"
        assert "429" in execs[0]["error"]


# ---------------------------------------------------------------------------
# SchedulerService — manual trigger
# ---------------------------------------------------------------------------

class TestManualTrigger:
    def _setup(self, tmp_db: str, tmp_path: Path):
        (tmp_path / "schedules.yaml").write_text(
            "schedules:\n"
            "  - id: hw_daily\n"
            "    source_id: hellowork\n"
            "    label: HelloWork\n"
            "    enabled: true\n"
            "    startup_policy: run_once_per_day\n"
            "    retry_max: 0\n"
            "    retry_delay_seconds: 300\n"
        )
        handler = _FakeHandler()

        # Pre-insert a completed execution today so the startup trigger skips
        from src.scheduler.storage import SchedulerStorage
        storage = SchedulerStorage(db_path=tmp_db)
        storage.init_db()
        storage.seed_from_yaml(tmp_path / "schedules.yaml")
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        exec_id = str(uuid.uuid4())
        conn = storage._get_conn()
        conn.execute(
            """INSERT INTO schedule_executions
               (id, definition_id, trigger, status, attempt, started_at, finished_at)
               VALUES (?, 'hw_daily', 'startup', 'completed', 1, ?, ?)""",
            (
                exec_id,
                (today_start + timedelta(minutes=30)).isoformat(),
                (today_start + timedelta(minutes=35)).isoformat(),
            ),
        )
        storage.close()

        from src.scheduler.service import SchedulerService
        svc = SchedulerService(
            db_path=tmp_db, config_dir=str(tmp_path), handlers={"hellowork": handler}
        )
        return svc, handler

    def test_manual_trigger_runs_even_when_completed_today(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        svc, handler = self._setup(tmp_db, tmp_path)
        svc.start()
        try:
            time.sleep(0.3)  # start() dispatches nothing
            assert len(handler.dispatch_calls) == 0

            # A manual trigger runs even though a run completed today
            exec_id = svc.trigger_manual("hw_daily")
            assert exec_id is not None
            time.sleep(0.5)

            assert len(handler.dispatch_calls) == 1
        finally:
            svc.stop()

    def test_manual_trigger_raises_on_unknown_definition(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        svc, _ = self._setup(tmp_db, tmp_path)
        svc.start()
        try:
            with pytest.raises(ValueError, match="hw_daily_nonexistent"):
                svc.trigger_manual("hw_daily_nonexistent")
        finally:
            svc.stop()

    def test_manual_trigger_raises_when_already_running(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        svc, handler = self._setup(tmp_db, tmp_path)
        handler._running = True
        svc.start()
        try:
            with pytest.raises(RuntimeError, match="already running"):
                svc.trigger_manual("hw_daily")
        finally:
            svc.stop()


# ---------------------------------------------------------------------------
# SchedulerService — concurrent reservation protection
# ---------------------------------------------------------------------------

class TestConcurrentReservation:
    def test_two_reservations_only_one_succeeds(self, tmp_db: str) -> None:
        """Two concurrent scheduler instances each with their own connection.

        In production each process (or dispatch thread) creates its own
        SchedulerStorage instance. The SQLite BEGIN IMMEDIATE lock ensures
        only one reservation wins even when they race.
        """
        from src.scheduler.storage import SchedulerStorage

        # Seed the definition using a short-lived storage instance
        seed = SchedulerStorage(db_path=tmp_db)
        seed.init_db()
        seed.upsert_definition(_make_definition("d1"))
        seed.close()

        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        results: list[str | None] = []
        barrier = threading.Barrier(2)

        def try_reserve():
            # Each thread owns its own connection — mirrors real-world usage
            s = SchedulerStorage(db_path=tmp_db)
            s.init_db()
            barrier.wait()
            res = s.try_reserve_execution(
                "d1", trigger="startup", no_completed_since=today_start
            )
            results.append(res)
            s.close()

        t1 = threading.Thread(target=try_reserve)
        t2 = threading.Thread(target=try_reserve)
        t1.start()
        t2.start()
        t1.join(timeout=5)
        t2.join(timeout=5)

        non_none = [r for r in results if r is not None]
        assert len(non_none) == 1  # exactly one reservation succeeds


# ---------------------------------------------------------------------------
# Trigger values stored in the DB
# ---------------------------------------------------------------------------

class TestTriggerValues:
    def test_manual_trigger_stored(self, tmp_db: str, tmp_path: Path) -> None:
        (tmp_path / "schedules.yaml").write_text(
            "schedules:\n"
            "  - id: t_daily\n"
            "    source_id: ts\n"
            "    label: T\n"
            "    enabled: true\n"
            "    startup_policy: run_once_per_day\n"
            "    retry_max: 0\n"
            "    retry_delay_seconds: 300\n"
        )
        handler = _FakeHandler()
        from src.scheduler.service import SchedulerService
        svc = SchedulerService(db_path=tmp_db, config_dir=str(tmp_path), handlers={"ts": handler})
        from src.scheduler.storage import SchedulerStorage
        svc.start()
        storage = SchedulerStorage(db_path=tmp_db)
        storage.init_db()
        assert storage.list_executions("t_daily") == []   # start() stores no execution
        storage.close()

        assert svc.trigger_manual("t_daily") is not None
        svc.join_dispatches(timeout=5)
        svc.stop()

        storage = SchedulerStorage(db_path=tmp_db)
        storage.init_db()
        execs = storage.list_executions("t_daily")
        storage.close()

        assert len(execs) == 1
        assert execs[0]["trigger"] == "manual"


# ---------------------------------------------------------------------------
# HelloWork handler integration (not a live scan — handler protocol only)
# ---------------------------------------------------------------------------

class TestHelloWorkHandler:
    def test_is_running_delegates_to_scanner(self) -> None:
        from src.scheduler.service import HelloWorkHandler
        mock_scanner = MagicMock()
        mock_scanner.is_scanning.return_value = True
        handler = HelloWorkHandler(scanner=mock_scanner)
        assert handler.is_running() is True
        mock_scanner.is_scanning.return_value = False
        assert handler.is_running() is False

    def test_dispatch_calls_run_scan(self) -> None:
        from src.scheduler.service import HelloWorkHandler
        mock_scanner = MagicMock()
        mock_scanner.run_scan.return_value = "scan-001"
        mock_scanner.last_scan_completed.return_value = True
        handler = HelloWorkHandler(scanner=mock_scanner)
        result = handler.dispatch()
        assert result.run_ref == "scan-001"
        assert result.completed is True
        mock_scanner.run_scan.assert_called_once()

    def test_dispatch_not_completed_when_scanner_stopped_for_shutdown(self) -> None:
        from src.scheduler.service import HelloWorkHandler
        mock_scanner = MagicMock()
        mock_scanner.run_scan.return_value = "scan-002"
        mock_scanner.last_scan_completed.return_value = False
        handler = HelloWorkHandler(scanner=mock_scanner)
        result = handler.dispatch()
        assert result.run_ref == "scan-002"
        assert result.completed is False

    def test_dispatch_not_completed_when_run_scan_returns_none(self) -> None:
        """run_scan() returning None (already scanning) must not be reported
        as completed, regardless of what last_scan_completed() says (it
        would reflect a *previous* run, not this dispatch attempt)."""
        from src.scheduler.service import HelloWorkHandler
        mock_scanner = MagicMock()
        mock_scanner.run_scan.return_value = None
        mock_scanner.last_scan_completed.return_value = True
        handler = HelloWorkHandler(scanner=mock_scanner)
        result = handler.dispatch()
        assert result.run_ref is None
        assert result.completed is False


# ---------------------------------------------------------------------------
# Auto-pipeline trigger after scan completion
#
# Requirements verified:
#   1. Successful scan → pipeline automatically starts
#   2. Failed scan (dispatch raises) → pipeline does NOT start
#   3. Scan returns None (cancelled/no results) → pipeline does NOT start
#   4. Duplicate completion while pipeline already running → only one pipeline run
#   5. Manual pipeline execution still works (independent of scheduler)
#   6. Auto-triggered run is recorded exactly like a manual run
# ---------------------------------------------------------------------------

class _FakePipelineRunner:
    """Minimal stand-in for PipelineRunner used by SchedulerService._dispatch."""

    def __init__(self, initially_running: bool = False) -> None:
        self.start_calls: list[str] = []
        self._running = initially_running

    def is_running(self) -> bool:
        return self._running

    def start_run(self) -> str:
        if self._running:
            raise RuntimeError("A pipeline run is already in progress")
        run_id = f"pipeline-{len(self.start_calls)}"
        self.start_calls.append(run_id)
        self._running = True
        return run_id


class TestAutoPipelineTrigger:
    """Tests that SchedulerService._dispatch auto-triggers the pipeline."""

    def _write_schedules(self, config_dir: Path) -> None:
        (config_dir / "schedules.yaml").write_text(
            "schedules:\n"
            "  - id: hw_daily\n"
            "    source_id: hellowork\n"
            "    label: HelloWork\n"
            "    enabled: true\n"
            "    startup_policy: run_once_per_day\n"
            "    retry_max: 0\n"
            "    retry_delay_seconds: 300\n"
        )

    def _build_service(
        self,
        tmp_db: str,
        config_dir: Path,
        handler: _FakeHandler,
        pipeline_runner: _FakePipelineRunner,
    ):
        from src.scheduler.service import SchedulerService
        return SchedulerService(
            db_path=tmp_db,
            config_dir=str(config_dir),
            handlers={"hellowork": handler},
            pipeline_runner=pipeline_runner,
        )

    # 1. Successful scan → pipeline starts
    def test_successful_scan_triggers_pipeline(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        self._write_schedules(tmp_path)
        handler = _FakeHandler()  # dispatch() returns a non-None scan_id
        pipeline = _FakePipelineRunner()
        svc = self._build_service(tmp_db, tmp_path, handler, pipeline)
        svc.start()
        svc.trigger_manual("hw_daily")
        svc.join_dispatches(timeout=5)
        svc.stop()

        assert len(handler.dispatch_calls) == 1, "scan should have run once"
        assert len(pipeline.start_calls) == 1, "pipeline should have been auto-triggered"

    # 2. Failed scan (exception) → pipeline does NOT start
    def test_failed_scan_does_not_trigger_pipeline(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        self._write_schedules(tmp_path)

        class FailHandler:
            def is_running(self) -> bool:
                return False
            def dispatch(self) -> str:
                raise RuntimeError("HelloWork returned 429")

        pipeline = _FakePipelineRunner()
        from src.scheduler.service import SchedulerService
        svc = SchedulerService(
            db_path=tmp_db,
            config_dir=str(tmp_path),
            handlers={"hellowork": FailHandler()},
            pipeline_runner=pipeline,
        )
        svc.start()
        svc.trigger_manual("hw_daily")
        svc.join_dispatches(timeout=5)
        svc.stop()

        assert len(pipeline.start_calls) == 0, "pipeline must NOT start after a failed scan"

    # 3. Scan returns None (cancelled / empty) → pipeline does NOT start
    def test_scan_returning_none_does_not_trigger_pipeline(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        self._write_schedules(tmp_path)

        class NoneHandler:
            def is_running(self) -> bool:
                return False
            def dispatch(self):
                from src.scheduler.service import DispatchResult
                return DispatchResult(run_ref=None, completed=False)  # cancelled / nothing to do

        pipeline = _FakePipelineRunner()
        from src.scheduler.service import SchedulerService
        svc = SchedulerService(
            db_path=tmp_db,
            config_dir=str(tmp_path),
            handlers={"hellowork": NoneHandler()},
            pipeline_runner=pipeline,
        )
        svc.start()
        svc.trigger_manual("hw_daily")
        svc.join_dispatches(timeout=5)
        svc.stop()

        assert len(pipeline.start_calls) == 0, "pipeline must NOT start when scan returns None"

    # 4. Pipeline already running when scan completes → no second pipeline run
    def test_duplicate_completion_only_one_pipeline_run(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        self._write_schedules(tmp_path)
        handler = _FakeHandler()
        # Mark pipeline as already running before the scan finishes
        pipeline = _FakePipelineRunner(initially_running=True)
        svc = self._build_service(tmp_db, tmp_path, handler, pipeline)
        svc.start()
        svc.trigger_manual("hw_daily")
        svc.join_dispatches(timeout=5)
        svc.stop()

        # Scan ran, but pipeline was already busy → no extra pipeline start
        assert len(handler.dispatch_calls) == 1
        assert len(pipeline.start_calls) == 0, (
            "pipeline.start_run must NOT be called when pipeline is already running"
        )

    # 5. No pipeline_runner configured → scheduler still works, no crash
    def test_no_pipeline_runner_does_not_crash(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        self._write_schedules(tmp_path)
        handler = _FakeHandler()
        from src.scheduler.service import SchedulerService
        svc = SchedulerService(
            db_path=tmp_db,
            config_dir=str(tmp_path),
            handlers={"hellowork": handler},
            pipeline_runner=None,  # not configured
        )
        svc.start()
        svc.trigger_manual("hw_daily")
        svc.join_dispatches(timeout=5)
        svc.stop()
        # No crash, scan completed normally
        assert len(handler.dispatch_calls) == 1

    # 6. Auto-triggered run_ref is recorded in the execution row (visible in run history)
    def test_auto_triggered_run_ref_recorded(
        self, tmp_db: str, tmp_path: Path
    ) -> None:
        self._write_schedules(tmp_path)
        handler = _FakeHandler()
        pipeline = _FakePipelineRunner()
        svc = self._build_service(tmp_db, tmp_path, handler, pipeline)
        svc.start()
        svc.trigger_manual("hw_daily")
        svc.join_dispatches(timeout=5)
        svc.stop()

        from src.scheduler.storage import SchedulerStorage
        storage = SchedulerStorage(db_path=tmp_db)
        storage.init_db()
        execs = storage.list_executions("hw_daily")
        storage.close()

        assert len(execs) >= 1
        exec_row = execs[0]
        assert exec_row["status"] == "completed"
        assert exec_row["run_ref"] is not None, "scan_id (run_ref) must be persisted"
        # The pipeline run_id is separate — the scheduler records the scan ref, not pipeline ref.
        # Verify the pipeline was triggered separately.
        assert len(pipeline.start_calls) == 1


# ---------------------------------------------------------------------------
# A schedule an earlier release stored for the removed LinkedIn scanner
# ---------------------------------------------------------------------------

def test_a_stored_linkedin_schedule_is_kept_never_dispatched_and_not_listed(tmp_db: str, tmp_path: Path) -> None:
    from src.scheduler.service import SchedulerService
    from src.scheduler.storage import SchedulerStorage

    storage = SchedulerStorage(tmp_db)
    storage.init_db()
    for sid, source in (("linkedin_daily", "linkedin"), ("hw_daily", "hellowork")):
        storage.upsert_definition({"id": sid, "source_id": source, "label": source, "enabled": True,
                                   "startup_policy": "run_once_per_day", "retry_max": 0,
                                   "retry_delay_seconds": 300})
    storage.close()
    handler = _FakeHandler()
    svc = SchedulerService(db_path=tmp_db, config_dir=str(tmp_path), handlers={"hellowork": handler})
    svc.trigger_manual("hw_daily")
    with pytest.raises(ValueError):
        svc.trigger_manual("linkedin_daily")                         # no handler
    svc.join_dispatches(timeout=5)

    assert len(handler.dispatch_calls) == 1                          # only HelloWork ran
    listed = {row["id"] for row in svc.get_status()["schedules"]}
    assert "linkedin_daily" not in listed and "hw_daily" in listed
    storage = SchedulerStorage(tmp_db)
    try:
        assert storage.get_definition("linkedin_daily") is not None   # nothing deleted
        assert storage.list_executions("linkedin_daily") == []        # never dispatched
    finally:
        storage.close()


# ---------------------------------------------------------------------------
# The pipeline schedule and PipelineHandler (issue #76; moved from
# test_scheduler_pipeline_daily.py when issue #344 removed the automatic runs)
# ---------------------------------------------------------------------------

class _Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class _Handler:
    """A source handler whose runs complete at once; ``running`` simulates a busy source."""

    def __init__(self) -> None:
        self.dispatch_calls = 0
        self.running = False

    def is_running(self) -> bool:
        return self.running

    def dispatch(self) -> DispatchResult:
        self.dispatch_calls += 1
        return DispatchResult(run_ref=str(uuid.uuid4()), completed=True)


class _IdleRunner:
    """The pipeline_runner the service consults after a scan (never itself running here)."""

    def __init__(self) -> None:
        self.direct_starts = 0

    def is_running(self) -> bool:
        return False

    def start_run(self) -> str:
        self.direct_starts += 1
        return str(uuid.uuid4())


def _defs(config_dir: Path) -> None:
    (config_dir / "schedules.yaml").write_text(
        """schedules:
  - id: pipeline_daily
    source_id: pipeline
    label: Search
    enabled: true
    startup_policy: disabled
    retry_max: 1
    retry_delay_seconds: 1800
  - id: scan_daily
    source_id: scan
    label: A scan
    enabled: true
    startup_policy: disabled
    retry_max: 0
    retry_delay_seconds: 300
""",
        encoding="utf-8",
    )


def _service(
    tmp_path: Path,
    handlers: dict,
    *,
    profile_saved: bool = True,
    clock: _Clock | None = None,
    runner: _IdleRunner | None = None,
) -> SchedulerService:
    _defs(tmp_path)
    if profile_saved:
        (tmp_path / "profile.local.yaml").write_text("target_titles: []\n", encoding="utf-8")
    svc = SchedulerService(
        db_path=str(tmp_path / "scheduler.db"), config_dir=str(tmp_path), handlers=handlers,
        pipeline_runner=runner, clock=clock,
    )
    storage = SchedulerStorage(str(tmp_path / "scheduler.db"), clock=clock)
    storage.init_db()
    storage.seed_from_yaml(tmp_path / "schedules.yaml")
    storage.close()
    return svc


def _executions(tmp_path: Path, definition_id: str) -> list[dict]:
    storage = SchedulerStorage(str(tmp_path / "scheduler.db"))
    try:
        return storage.list_executions(definition_id=definition_id, limit=50)
    finally:
        storage.close()


def test_a_completed_scan_starts_the_pipeline_through_its_schedule(tmp_path: Path) -> None:
    pipeline, scan, runner = _Handler(), _Handler(), _IdleRunner()
    svc = _service(tmp_path, {PIPELINE_SOURCE_ID: pipeline, "scan": scan}, runner=runner)
    assert svc.trigger_manual("scan_daily") is not None
    svc.join_dispatches(timeout=5)
    svc.join_dispatches(timeout=5)          # the run the scan's completion started

    assert scan.dispatch_calls == 1
    assert pipeline.dispatch_calls == 1
    assert runner.direct_starts == 0
    runs = _executions(tmp_path, "pipeline_daily")
    assert [(r["trigger"], r["status"]) for r in runs] == [("after_scan", "completed")]


def test_a_failed_pipeline_start_leaves_the_scan_completed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pipeline, scan, runner = _Handler(), _Handler(), _IdleRunner()
    svc = _service(tmp_path, {PIPELINE_SOURCE_ID: pipeline, "scan": scan}, runner=runner)
    start = svc.trigger_manual

    def schedule_gone(definition_id: str, trigger: str = "manual") -> str | None:
        if trigger == "after_scan":
            raise ValueError(f"Schedule {definition_id!r} is disabled")
        return start(definition_id, trigger)

    monkeypatch.setattr(svc, "trigger_manual", schedule_gone)
    assert svc.trigger_manual("scan_daily") is not None
    svc.join_dispatches(timeout=5)
    assert [r["status"] for r in _executions(tmp_path, "scan_daily")] == ["completed"]
    assert pipeline.dispatch_calls == 0


def test_without_a_pipeline_schedule_a_scan_still_starts_the_runner(tmp_path: Path) -> None:
    scan, runner = _Handler(), _IdleRunner()
    svc = _service(tmp_path, {"scan": scan}, runner=runner)
    assert svc.trigger_manual("scan_daily") is not None
    svc.join_dispatches(timeout=5)
    assert runner.direct_starts == 1


def test_a_pipeline_run_does_not_start_another(tmp_path: Path) -> None:
    pipeline, runner = _Handler(), _IdleRunner()
    svc = _service(tmp_path, {PIPELINE_SOURCE_ID: pipeline}, runner=runner)
    assert svc.trigger_manual("pipeline_daily") is not None
    svc.join_dispatches(timeout=5)
    svc.join_dispatches(timeout=5)
    assert pipeline.dispatch_calls == 1
    assert runner.direct_starts == 0
    assert len(_executions(tmp_path, "pipeline_daily")) == 1


class _WaitingHandler(_Handler):
    """A pipeline handler whose adopted runs end with ``outcome``."""

    def __init__(self, completed: bool = True) -> None:
        super().__init__()
        self.completed = completed
        self.waited: list[str] = []

    def wait(self, run_id: str) -> DispatchResult:
        self.waited.append(run_id)
        return DispatchResult(run_ref=run_id, completed=self.completed)


def test_a_completed_manual_run_counts_for_the_day(tmp_path: Path) -> None:
    pipeline = _WaitingHandler()
    svc = _service(tmp_path, {PIPELINE_SOURCE_ID: pipeline})
    assert svc.adopt_pipeline_run("run-1") is not None
    svc.join_dispatches(timeout=5)
    assert pipeline.waited == ["run-1"]
    runs = _executions(tmp_path, "pipeline_daily")
    assert [(r["trigger"], r["status"], r["run_ref"]) for r in runs] == [("manual", "completed", "run-1")]
    assert pipeline.dispatch_calls == 0


def test_a_manual_run_is_not_recorded_without_a_pipeline_schedule(tmp_path: Path) -> None:
    svc = _service(tmp_path, {"scan": _Handler()})
    assert svc.adopt_pipeline_run("run-1") is None


class _Runner:
    """A PipelineRunner stand-in: start_run records a run that finishes with ``outcome``
    once ``release`` is set."""

    def __init__(self, db_path: str, outcome: str = "completed", busy: bool = False,
                 stats: dict | None = None) -> None:
        self._db_path = db_path
        self._outcome = outcome
        self._stats = stats or {}
        self._busy = busy
        self._current: str | None = None
        self.release = threading.Event()
        self.release.set()

    def is_running(self) -> bool:
        return self._busy or self._current is not None

    def current_run_id(self) -> str | None:
        return self._current

    def start_run(self) -> str:
        if self._busy:
            raise RuntimeError("A pipeline run is already in progress")
        run_id = str(uuid.uuid4())
        rs = RunStorage(db_path=self._db_path)
        rs.init_db()
        rs.create_run(run_id)
        rs.close()
        self._current = run_id

        def finish() -> None:
            self.release.wait(5)
            rs2 = RunStorage(db_path=self._db_path)
            if self._outcome == "completed":
                rs2.complete_run(run_id, self._stats)
            else:
                rs2.fail_run(run_id, "boom")
            rs2.close()
            self._current = None

        threading.Thread(target=finish, daemon=True).start()
        return run_id


@pytest.mark.parametrize("outcome,completed", [("completed", True), ("failed", False)])
def test_handler_reports_the_run_outcome(tmp_path: Path, outcome: str, completed: bool) -> None:
    db = str(tmp_path / "jobs.db")
    handler = PipelineHandler(runner=_Runner(db, outcome), db_path=db, poll_seconds=0.01)
    result = handler.dispatch()
    assert result.run_ref is not None
    assert (result.completed, result.interrupted) == (completed, False)


def test_a_run_that_reached_no_source_is_not_the_days_run(tmp_path: Path) -> None:
    """Waking up offline at the daily time: the run completes with every source unreachable
    (the pipeline marks a network outage). It counts as a failed attempt, retried after its
    backoff, not as the day's run."""
    db = str(tmp_path / "jobs.db")
    offline = {"by_source": {"france-travail-web": {"status": "failed", "network_outage": True},
                             "eures": {"status": "failed", "network_outage": True}}}
    result = PipelineHandler(runner=_Runner(db, stats=offline), db_path=db, poll_seconds=0.01).dispatch()
    assert (result.completed, result.interrupted) == (False, False)
    one_down = {"by_source": {"france-travail-web": {"status": "completed"}, "eures": {"status": "failed"}}}
    assert PipelineHandler(runner=_Runner(db, stats=one_down), db_path=db, poll_seconds=0.01).dispatch().completed


def test_handler_reports_interrupted_on_shutdown(tmp_path: Path) -> None:
    db = str(tmp_path / "jobs.db")
    runner = _Runner(db)
    runner.release.clear()                  # the run never finishes on its own
    shutdown = threading.Event()
    handler = PipelineHandler(runner=runner, db_path=db, shutdown_event=shutdown, poll_seconds=0.01)
    threading.Timer(0.05, shutdown.set).start()
    result = handler.dispatch()
    runner.release.set()
    assert (result.completed, result.interrupted) == (False, True)


def test_handler_skips_when_a_run_is_already_in_progress(tmp_path: Path) -> None:
    db = str(tmp_path / "jobs.db")
    handler = PipelineHandler(runner=_Runner(db, busy=True), db_path=db, poll_seconds=0.01)
    assert handler.is_running() is True
    assert handler.dispatch() == DispatchResult(run_ref=None, completed=False)


# ---------------------------------------------------------------------------
# One click: the user's search, then the HelloWork scan, then a follow-up search
# (issue #344, owner Q12 refined and Q13)
# ---------------------------------------------------------------------------

class _ChainPipeline:
    """Pipeline handler: ``wait`` (an adopted user run) blocks until ``release`` is set."""

    def __init__(self, completed: bool = True) -> None:
        self.release = threading.Event()
        self.completed = completed
        self.dispatch_calls = 0
        self.waited: list[str] = []

    def is_running(self) -> bool:
        return False

    def wait(self, run_id: str) -> DispatchResult:
        self.waited.append(run_id)
        assert self.release.wait(5), "the test never released the user's run"
        return DispatchResult(run_ref=run_id, completed=self.completed)

    def dispatch(self) -> DispatchResult:      # the follow-up (after_scan) search
        self.dispatch_calls += 1
        return DispatchResult(run_ref=str(uuid.uuid4()), completed=True)


class _ChainScan:
    """HelloWork handler double; ``scanned`` is set by each dispatch."""

    def __init__(self, *, running: bool = False, paused: bool = False,
                 rate_limited_until: str | None = None, checkpoint: str | None = None) -> None:
        self.running = running
        self.paused = paused
        self.until = rate_limited_until
        self.checkpoint = checkpoint
        self.dispatch_calls = 0
        self.scanned = threading.Event()

    def is_running(self) -> bool:
        return self.running

    def is_paused(self) -> bool:
        return self.paused

    def rate_limited_until(self) -> str | None:
        return self.until

    def interrupted_checkpoint_id(self) -> str | None:
        return self.checkpoint

    def dispatch(self) -> DispatchResult:
        self.dispatch_calls += 1
        self.scanned.set()
        return DispatchResult(run_ref=str(uuid.uuid4()), completed=True)


def _chain_service(tmp_path: Path, scan: Any, pipeline: _ChainPipeline | None = None,
                   ) -> tuple[SchedulerService, _ChainPipeline]:
    pipeline = pipeline or _ChainPipeline()
    (tmp_path / "schedules.yaml").write_text(
        "schedules:\n"
        "  - id: pipeline_daily\n    source_id: pipeline\n    label: Search\n    enabled: true\n"
        "    startup_policy: disabled\n    retry_max: 1\n    retry_delay_seconds: 1800\n"
        "  - id: hellowork_daily\n    source_id: hellowork\n    label: HelloWork scan\n"
        "    enabled: true\n    startup_policy: disabled\n    retry_max: 0\n"
        "    retry_delay_seconds: 300\n",
        encoding="utf-8",
    )
    svc = SchedulerService(
        db_path=str(tmp_path / "scheduler.db"), config_dir=str(tmp_path),
        handlers={PIPELINE_SOURCE_ID: pipeline, "hellowork": scan}, pipeline_runner=_IdleRunner(),
    )
    svc.start()
    return svc, pipeline


def _join_all(svc: SchedulerService) -> None:
    """Join until no dispatch thread is alive (a chained dispatch starts from inside another)."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        svc.join_dispatches(timeout=5)
        if not any(t.is_alive() for t in svc._dispatch_threads):
            return
    raise AssertionError("dispatch threads still alive")


def test_a_users_search_starts_the_hellowork_scan_only_after_it_finished(tmp_path: Path) -> None:
    scan = _ChainScan()
    svc, pipeline = _chain_service(tmp_path, scan)
    assert svc.adopt_pipeline_run("run-1") is not None
    time.sleep(0.2)
    assert scan.dispatch_calls == 0                 # the user's run is still running
    pipeline.release.set()
    assert scan.scanned.wait(5)
    _join_all(svc)
    assert scan.dispatch_calls == 1
    runs = _executions(tmp_path, "hellowork_daily")
    assert [(r["trigger"], r["status"]) for r in runs] == [("with_search", "completed")]


def test_a_failed_search_still_starts_the_scan(tmp_path: Path) -> None:
    scan = _ChainScan()
    svc, pipeline = _chain_service(tmp_path, scan, _ChainPipeline(completed=False))
    assert svc.adopt_pipeline_run("run-1") is not None
    pipeline.release.set()
    assert scan.scanned.wait(5)
    _join_all(svc)
    assert [r["status"] for r in _executions(tmp_path, "pipeline_daily")
            if r["trigger"] == "manual"] == ["failed"]
    assert scan.dispatch_calls == 1


def test_a_follow_up_search_never_starts_another_scan(tmp_path: Path) -> None:
    scan = _ChainScan()
    svc, pipeline = _chain_service(tmp_path, scan)
    assert svc.trigger_manual("hellowork_daily") is not None
    _join_all(svc)
    follow_ups = [r for r in _executions(tmp_path, "pipeline_daily") if r["trigger"] == "after_scan"]
    assert [r["status"] for r in follow_ups] == ["completed"]
    assert pipeline.dispatch_calls == 1
    assert scan.dispatch_calls == 1
    assert len(_executions(tmp_path, "hellowork_daily")) == 1


def test_start_scans_with_search_leaves_running_and_rate_limited_scans_alone(tmp_path: Path) -> None:
    running = _ChainScan(running=True)
    svc, _ = _chain_service(tmp_path, running)
    assert svc.start_scans_with_search() == {"hellowork": "running"}

    until = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    limited = _ChainScan(rate_limited_until=until)
    (tmp_path / "b").mkdir()
    svc, _ = _chain_service(tmp_path / "b", limited)
    assert svc.start_scans_with_search() == {"hellowork": f"rate_limited_until {until}"}
    _join_all(svc)
    assert running.dispatch_calls == 0 and limited.dispatch_calls == 0


def test_an_expired_rate_limit_marker_does_not_block(tmp_path: Path) -> None:
    for i, until in enumerate(((datetime.now(UTC) - timedelta(minutes=1)).isoformat(), "not a time")):
        scan = _ChainScan(rate_limited_until=until)
        (tmp_path / str(i)).mkdir()
        svc, _ = _chain_service(tmp_path / str(i), scan)
        result = svc.start_scans_with_search()
        assert set(result) == {"hellowork"} and result["hellowork"] not in (
            "running", "scheduler_paused", "no_schedule") and not result["hellowork"].startswith("rate")
        assert scan.scanned.wait(5)
        _join_all(svc)
        assert scan.dispatch_calls == 1


def test_no_scan_is_chained_while_the_scheduler_is_paused_or_stopping(tmp_path: Path) -> None:
    for i, block in enumerate(("pause", "stop")):
        scan = _ChainScan()
        (tmp_path / block).mkdir()
        svc, pipeline = _chain_service(tmp_path / block, scan)
        assert svc.adopt_pipeline_run(f"run-{i}") is not None
        if block == "pause":
            svc.pause_all()
        else:
            svc.stop()
        pipeline.release.set()
        _join_all(svc)
        assert scan.dispatch_calls == 0, block
        assert _executions(tmp_path / block, "hellowork_daily") == []


def test_start_scans_with_search_reports_a_paused_scheduler(tmp_path: Path) -> None:
    scan = _ChainScan()
    svc, _ = _chain_service(tmp_path, scan)
    svc.pause_all()
    assert svc.start_scans_with_search() == {"hellowork": "scheduler_paused"}
    assert scan.dispatch_calls == 0


def test_a_chained_scan_is_skipped_if_the_scheduler_was_paused_before_it_started(tmp_path: Path) -> None:
    svc_box: list[SchedulerService] = []

    class _PausedMeanwhile(_ChainScan):
        reads = 0

        def is_running(self) -> bool:
            self.reads += 1
            if self.reads == 1:
                svc_box[0]._paused.set()       # a pause_all() landing right after the checks
            return False

    scan = _PausedMeanwhile()
    svc, _ = _chain_service(tmp_path, scan)
    svc_box.append(svc)
    exec_id = svc.start_scans_with_search()["hellowork"]
    _join_all(svc)
    assert scan.dispatch_calls == 0
    runs = _executions(tmp_path, "hellowork_daily")
    assert [(r["id"], r["trigger"], r["status"]) for r in runs] == [(exec_id, "with_search", "skipped")]
    assert "scheduler paused" in runs[0]["error"]


def test_a_paused_scan_is_resumed_by_the_chain(tmp_path: Path) -> None:
    scan = _ChainScan(paused=True)
    svc, pipeline = _chain_service(tmp_path, scan)
    assert svc.adopt_pipeline_run("run-1") is not None
    pipeline.release.set()
    assert scan.scanned.wait(5)
    _join_all(svc)
    assert scan.dispatch_calls == 1
    assert [r["trigger"] for r in _executions(tmp_path, "hellowork_daily")] == ["with_search"]


def test_resume_all_still_leaves_a_scan_paused_outside_pause_all_and_the_next_search_resumes_it(
    tmp_path: Path,
) -> None:
    scan = _ChainScan(paused=True)
    svc, pipeline = _chain_service(tmp_path, scan)
    svc.pause_all()                          # nothing running: the paused scan is not "ours"
    assert svc.resume_all() == []
    assert scan.dispatch_calls == 0
    assert svc.adopt_pipeline_run("run-1") is not None
    pipeline.release.set()
    assert scan.scanned.wait(5)
    _join_all(svc)
    assert scan.dispatch_calls == 1


def test_a_mock_handler_is_chained(tmp_path: Path) -> None:
    scan = MagicMock()
    scan.is_running.return_value = False
    scan.dispatch.return_value = DispatchResult(run_ref="scan-1", completed=True)
    svc, pipeline = _chain_service(tmp_path, scan)
    assert svc.adopt_pipeline_run("run-1") is not None
    pipeline.release.set()
    _join_all(svc)
    assert scan.dispatch.call_count == 1


def test_an_interrupted_scan_is_continued_by_the_chain(tmp_path: Path) -> None:
    scan = _ChainScan(checkpoint="scan-0")
    svc, pipeline = _chain_service(tmp_path, scan)
    assert svc.adopt_pipeline_run("run-1") is not None
    pipeline.release.set()
    assert scan.scanned.wait(5)
    _join_all(svc)
    assert [r["trigger"] for r in _executions(tmp_path, "hellowork_daily")] == ["with_search"]


def test_the_completed_scan_starts_the_follow_up_search(tmp_path: Path) -> None:
    scan = _ChainScan()
    svc, pipeline = _chain_service(tmp_path, scan)
    assert svc.adopt_pipeline_run("run-1") is not None
    pipeline.release.set()
    assert scan.scanned.wait(5)
    _join_all(svc)
    runs = _executions(tmp_path, "pipeline_daily")
    assert sorted(r["trigger"] for r in runs) == ["after_scan", "manual"]
    assert pipeline.dispatch_calls == 1


# ---------------------------------------------------------------------------
# The day's scan, asked by the tray at Windows sign-in (issue #365)
# ---------------------------------------------------------------------------

class _DayScan(_ChainScan):
    """A HelloWork handler double that runs until ``finish`` or a pause request."""

    def __init__(self, *, completed: bool = True, blocking: bool = False) -> None:
        super().__init__()
        self.completed = completed
        self.done = self.held_today = False
        self.finish, self.pause = threading.Event(), threading.Event()
        self.pause_delay = 0.0
        if not blocking:
            self.finish.set()

    def done_today(self) -> bool:
        return self.done

    def paused_today(self) -> bool:
        return self.held_today

    def request_pause(self) -> bool:
        self.pause.set()
        return self.running

    def pause_requested(self) -> bool:
        return self.running and self.pause.is_set()

    def dispatch(self) -> DispatchResult:
        self.dispatch_calls += 1
        self.running = True
        self.pause.clear()
        self.scanned.set()
        while not self.finish.is_set() and not self.pause.is_set():
            time.sleep(0.01)
        paused = self.pause.is_set()
        if paused:
            time.sleep(self.pause_delay)
        self.running = False
        return DispatchResult(run_ref="scan", completed=self.completed and not paused, paused=paused)


def test_the_days_scan_runs_without_a_search_after_it(tmp_path: Path) -> None:
    scan = _DayScan()
    svc, pipeline = _chain_service(tmp_path, scan)
    svc.start_daily_scans()
    _join_all(svc)
    assert [(r["trigger"], r["status"]) for r in _executions(tmp_path, "hellowork_daily")] == [
        ("daily", "completed")]
    assert pipeline.dispatch_calls == 0
    assert _executions(tmp_path, "pipeline_daily") == []


def test_the_days_scan_is_left_alone_when_done_paused_or_searching(tmp_path: Path) -> None:
    scan = _DayScan()
    svc, pipeline = _chain_service(tmp_path, scan)
    scan.done = True
    assert svc.start_daily_scans() == {"hellowork": "done_today"}
    scan.done, scan.held_today = False, True
    assert svc.start_daily_scans() == {"hellowork": "paused_today"}
    scan.held_today = False
    pipeline.is_running = lambda: True  # type: ignore[method-assign]
    assert svc.start_daily_scans() == {"hellowork": "search_running"}
    svc.pause_all()
    assert svc.start_daily_scans() == {"hellowork": "scheduler_paused"}
    assert scan.dispatch_calls == 0


@pytest.mark.parametrize("completed", [True, False])
def test_the_days_scan_stops_trying_after_three_attempts(tmp_path: Path, completed: bool) -> None:
    scan = _DayScan(completed=completed)      # never "done today": no offers, or a failure
    svc, _pipeline = _chain_service(tmp_path, scan)
    for _ in range(3):
        svc.start_daily_scans()
        _join_all(svc)
    assert svc.start_daily_scans() == {"hellowork": "attempts_exhausted"}
    assert scan.dispatch_calls == 3
    svc.start_scans_with_search()             # a search still scans
    _join_all(svc)
    assert scan.dispatch_calls == 4


def test_no_scan_after_a_search_when_the_days_scan_is_done(tmp_path: Path) -> None:
    scan = _DayScan()
    scan.done = True
    svc, pipeline = _chain_service(tmp_path, scan)
    pipeline.release.set()
    assert svc.adopt_pipeline_run("run-1") is not None
    _join_all(svc)
    assert scan.dispatch_calls == 0


def test_a_search_pauses_the_running_scan_which_continues_after_it(tmp_path: Path) -> None:
    scan = _DayScan(blocking=True)
    scan.pause_delay = 0.5                    # the search ends before the scan reached its checkpoint
    svc, pipeline = _chain_service(tmp_path, scan)
    svc.start_daily_scans()
    assert scan.scanned.wait(5)
    pipeline.release.set()
    assert svc.adopt_pipeline_run("run-1") is not None
    deadline = time.monotonic() + 5
    while scan.dispatch_calls < 2:
        assert time.monotonic() < deadline, "the paused scan was never continued"
        time.sleep(0.02)
    scan.finish.set()
    _join_all(svc)
    runs = sorted((r["trigger"], r["status"]) for r in _executions(tmp_path, "hellowork_daily"))
    assert runs == [("daily", "interrupted"), ("with_search", "completed")]
