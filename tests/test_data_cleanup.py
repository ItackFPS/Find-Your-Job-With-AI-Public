"""Issue #86, slice 3: Settings › Data removes old expired offers, then compacts.

* Only offers expired for longer than the chosen age go, never one the user acted on
  (an application status); their derived rows go with them.
* The summary counts what each age choice would remove.
* The API runs the cleanup in the background, once at a time, and refuses while a
  search runs.

Temporary databases only.
"""

from __future__ import annotations

import sqlite3
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from src.models.job import Job
from src.storage.cleanup import data_summary, remove_expired
from src.storage.sqlite import Storage

NOW = datetime(2026, 10, 30, 8, 0, tzinfo=UTC)


def _seed(db: Path, now: datetime = NOW) -> None:
    Storage._initialized_paths.discard(str(db.resolve()))
    s = Storage(db_path=str(db))
    s.init_db()
    jobs = [Job(id=i, source="france-travail", title=f"Offre {i}", sources=["france-travail"])
            for i in ("old", "recent", "applied", "active")]
    for job in jobs:
        s.upsert_job(job)
    s.record_provenance(jobs, now - timedelta(days=400))
    s.close()
    conn = sqlite3.connect(str(db))
    old, recent = (now - timedelta(days=200)).isoformat(), (now - timedelta(days=10)).isoformat()
    for job_id, when in (("old", old), ("recent", recent), ("applied", old)):
        conn.execute("UPDATE jobs SET status = 'expired', expired_at = ?, expiry_reason = 'not_seen' WHERE id = ?",
                     (when, job_id))
    conn.execute("UPDATE jobs SET application_status = 'applied' WHERE id = 'applied'")
    conn.commit()
    conn.close()


def _ids(db: Path, table: str = "jobs", column: str = "id") -> set[str]:
    conn = sqlite3.connect(str(db))
    try:
        return {r[0] for r in conn.execute(f"SELECT {column} FROM {table}")}
    finally:
        conn.close()


def test_only_old_expired_offers_nobody_acted_on_are_removed(tmp_path: Path) -> None:
    db = tmp_path / "jobs.db"
    _seed(db)
    result = remove_expired(db, older_than_days=90, now=NOW)
    assert result["removed"] == 1
    assert _ids(db) == {"recent", "applied", "active"}
    assert "old" not in _ids(db, "job_provenance", "job_id")
    assert "old" not in _ids(db, "job_fts", "id")
    assert result["bytes_after"] > 0
    assert result["compacted"] is True
    # a safety copy holding the removed offer was made first
    backup = tmp_path / "backups" / result["backup"]
    assert "old" in _ids(backup)


def test_nothing_is_removed_without_a_safety_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from src.storage import cleanup

    db = tmp_path / "jobs.db"
    _seed(db)
    monkeypatch.setattr(cleanup, "backup_database", lambda *a, **k: None)   # e.g. a full disk
    with pytest.raises(cleanup.CleanupRefused):
        remove_expired(db, older_than_days=90, now=NOW)
    assert "old" in _ids(db)


def test_nothing_to_remove_makes_no_copy(tmp_path: Path) -> None:
    db = tmp_path / "jobs.db"
    _seed(db)
    result = remove_expired(db, older_than_days=3000, now=NOW)
    assert (result["removed"], result["backup"]) == (0, None)
    assert not (tmp_path / "backups").exists()


def test_the_summary_counts_what_each_age_would_remove(tmp_path: Path) -> None:
    db = tmp_path / "jobs.db"
    _seed(db)
    summary = data_summary(db, now=NOW)
    assert summary["offers"] == {"active": 1, "expired": 3}
    assert summary["removable_expired"] == {"30": 1, "90": 1, "180": 1}
    assert summary["database_bytes"] > 0
    with pytest.raises(ValueError):
        remove_expired(db, older_than_days=0, now=NOW)


def test_free_space_left_by_a_dropped_table_is_reported_then_given_back(tmp_path: Path) -> None:
    """With nothing to remove, the cleanup still compacts: the space of a dropped table (the
    tables of removed features, src/storage/migrations.py) returns to the disk."""
    db = tmp_path / "jobs.db"
    _seed(db)
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE job_snapshots (payload TEXT)")
    conn.executemany("INSERT INTO job_snapshots VALUES (?)", [("x" * 4000,)] * 500)
    conn.commit()
    conn.execute("DROP TABLE job_snapshots")
    conn.commit()
    conn.close()
    assert data_summary(db, now=NOW)["reclaimable_bytes"] >= 1_000_000
    result = remove_expired(db, older_than_days=180, now=NOW + timedelta(days=-150))
    assert (result["removed"], result["compacted"]) == (0, True)
    assert result["bytes_after"] < result["bytes_before"] - 1_000_000
    assert data_summary(db, now=NOW)["reclaimable_bytes"] == 0


class _Runner:
    def __init__(self, running: bool) -> None:
        self.running = running

    def is_running(self) -> bool:
        return self.running


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from fastapi.testclient import TestClient

    from src.api.app import app

    db = tmp_path / "jobs.db"
    # The API reads the real clock, so its offers are dated from now, not from the fixed NOW.
    _seed(db, now=datetime.now(UTC))
    for key, value in {"db_path": str(db), "runner": _Runner(False), "scheduler": None,
                       "hellowork_scanner": None}.items():
        monkeypatch.setitem(app.state._state, key, value)
    return TestClient(app)


def test_the_cleanup_runs_in_the_background(client) -> None:
    body = client.get("/api/settings/data").json()
    assert body["offers"]["expired"] == 3
    assert body["cleanup"]["state"] in ("idle", "done", "failed")

    r = client.post("/api/settings/data/cleanup", json={"older_than_days": 30})
    assert r.status_code == 202
    deadline = time.time() + 10
    while time.time() < deadline:
        state = client.get("/api/settings/data").json()["cleanup"]
        if state["state"] != "running":
            break
        time.sleep(0.05)
    assert state["state"] == "done"
    assert state["removed"] == 1                    # "old" only: "recent" expired 10 days ago
    assert client.get("/api/settings/data").json()["offers"]["expired"] == 2


def test_the_cleanup_waits_for_a_running_search(client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(client.app.state._state, "runner", _Runner(True))
    r = client.post("/api/settings/data/cleanup", json={"older_than_days": 30})
    assert (r.status_code, r.json()["detail"]) == (409, "search_running")
    assert client.post("/api/settings/data/cleanup", json={"older_than_days": 1}).status_code == 422


@pytest.mark.parametrize("method,path", [
    ("post", "/api/pipeline/run"),
    ("post", "/api/hellowork/scan"),
])
def test_no_search_or_scan_starts_during_a_cleanup(client, method: str, path: str) -> None:
    from src.api.routes.settings import _cleanup

    assert _cleanup.lock.acquire(blocking=False)
    try:
        r = getattr(client, method)(path)
        assert (r.status_code, r.json()["detail"]) == (409, "cleanup_running")
    finally:
        _cleanup.lock.release()


def test_removed_scan_routes_are_gone(client) -> None:
    assert client.post("/api/scheduler/run/pipeline_daily").status_code in (404, 405)
    assert client.get("/api/scheduler/executions").status_code == 404
    assert client.post("/api/hellowork/pause").status_code in (404, 405)
    assert client.post("/api/hellowork/resume").status_code in (404, 405)
    assert client.get("/api/embedding-model").status_code == 404


def test_count_removable_matches_what_would_be_removed(tmp_path: Path) -> None:
    from src.storage.cleanup import count_removable

    db = tmp_path / "jobs.db"
    _seed(db)
    assert count_removable(db, 90, now=NOW) == 1          # "old" only
    assert count_removable(db, 5, now=NOW) == 2           # "recent" too, never "applied"


def _wait_cleanup() -> dict:
    from src.api.routes import settings as settings_routes

    deadline = time.time() + 10
    while settings_routes._cleanup.lock.locked() and time.time() < deadline:
        time.sleep(0.05)
    return dict(settings_routes._cleanup.state)


def test_startup_removes_offers_expired_for_more_than_90_days(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from src.api.routes.settings import start_startup_cleanup

    db = tmp_path / "jobs.db"
    _seed(db, now=datetime.now(UTC))
    app = SimpleNamespace(state=SimpleNamespace(db_path=str(db), scheduler=None))
    assert start_startup_cleanup(app) is True
    state = _wait_cleanup()
    assert state["state"] == "done" and state["older_than_days"] == 90 and state["removed"] == 1
    assert _ids(db) == {"recent", "applied", "active"}
    # Nothing left to remove: the next start makes no copy and no compaction.
    backups = set((tmp_path / "backups").iterdir())
    assert start_startup_cleanup(app) is False
    assert set((tmp_path / "backups").iterdir()) == backups

