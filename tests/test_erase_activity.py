""""Effacer mon activité" on the dashboard (owner decision 2026-12-08).

Every application status is cleared, every offer the user reported as no longer available is
open again; collected offers and offers expired by a search are left as they are.

Temporary databases only.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.models.job import Job
from src.storage.sqlite import Storage

NOW = datetime(2026, 12, 8, 8, 0, tzinfo=UTC)


def _seed(db: Path) -> None:
    Storage._initialized_paths.discard(str(db.resolve()))
    s = Storage(db_path=str(db))
    s.init_db()
    for jid in ("applied", "reported", "expired", "plain"):
        s.upsert_job(Job(id=jid, source="france-travail", title=f"Offre {jid}", sources=["france-travail"]))
    s.update_application_status("applied", "applied")
    s.set_reported_expired("reported", True, NOW)
    s.close()
    conn = sqlite3.connect(str(db))
    conn.execute("UPDATE jobs SET status = 'expired', expired_at = ?, expiry_reason = 'not_seen' WHERE id = 'expired'",
                 (NOW.isoformat(),))
    conn.commit()
    conn.close()


def _rows(db: Path) -> dict[str, tuple]:
    conn = sqlite3.connect(str(db))
    try:
        return {r[0]: r[1:] for r in conn.execute("SELECT id, status, expiry_reason, application_status FROM jobs")}
    finally:
        conn.close()


def test_erase_clears_statuses_and_reopens_reported_offers_only(tmp_path: Path) -> None:
    db = tmp_path / "jobs.db"
    _seed(db)
    s = Storage(db_path=str(db))
    try:
        assert s.erase_activity() == {"application_statuses": 1, "reports": 1}
    finally:
        s.close()
    assert _rows(db) == {
        "applied": ("active", None, None),
        "reported": ("active", None, None),
        "expired": ("expired", "not_seen", None),     # expired by a search: left as it is
        "plain": ("active", None, None),
    }


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from fastapi.testclient import TestClient

    from src.api.app import app

    db = tmp_path / "jobs.db"
    _seed(db)
    monkeypatch.setitem(app.state._state, "db_path", str(db))
    return TestClient(app)


def test_the_dashboard_route_erases_and_reports_counts(client) -> None:
    r = client.post("/api/dashboard/erase-activity")
    assert (r.status_code, r.json()) == (200, {"application_statuses": 1, "reports": 1})
    assert client.post("/api/dashboard/erase-activity").json() == {"application_statuses": 0, "reports": 0}


def test_the_route_waits_for_a_running_cleanup(client) -> None:
    from src.api.routes import settings as settings_routes

    assert settings_routes._cleanup.lock.acquire(blocking=False)
    try:
        r = client.post("/api/dashboard/erase-activity")
        assert (r.status_code, r.json()["detail"]) == (409, "cleanup_running")
    finally:
        settings_routes._cleanup.lock.release()
