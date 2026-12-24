"""Offers the person has not opened yet ("Nouveautés", docs/design/2026-12-23-triage-design.md).

``jobs.seen_at`` is set when an offer is opened or given an application status. It only drives what
the list shows: it never changes a score, an order or what a search keeps.

Temporary databases only.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from src.models.job import Job
from src.storage.sqlite import Storage, seen_text

NOW = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)


def _offer(jid: str, **extra: Any) -> Job:
    return Job(id=jid, source="indeed", source_job_id=jid, canonical_url=f"https://example.test/{jid}",
               title=f"Offre {jid}", content_hash=f"hash-{jid}", **extra)


def _open(path: Path) -> Storage:
    Storage._initialized_paths.discard(str(path.resolve()))
    storage = Storage(db_path=str(path))
    storage.init_db()
    return storage


@pytest.fixture
def db(tmp_path: Path):  # noqa: ANN201
    storage = _open(tmp_path / "jobs.db")
    yield storage
    storage.close()


def _seen(storage: Storage, jid: str) -> datetime | None:
    job = storage.get_job_by_id(jid)
    assert job is not None
    return job.seen_at


def test_seen_dates_are_written_in_one_format() -> None:
    paris = datetime(2026, 12, 24, 9, 0, 0, 123987, tzinfo=timezone(timedelta(hours=1)))
    assert seen_text(paris) == "2026-12-24T08:00:00.123+00:00"
    assert seen_text(NOW) == "2026-12-24T08:00:00.000+00:00"   # same length, so text order is time order


def test_a_new_search_keeps_the_seen_date(db: Storage) -> None:
    db.upsert_job(_offer("a"))
    db.upsert_jobs_batch([_offer("b")])
    assert _seen(db, "a") is None
    assert db.mark_seen("a", NOW)
    assert db.mark_seen("b", NOW)
    db.upsert_job(_offer("a", description="changed"))
    db.upsert_jobs_batch([_offer("b", description="changed")])
    assert (_seen(db, "a"), _seen(db, "b")) == (NOW, NOW)


def test_marking_twice_keeps_the_first_date(db: Storage) -> None:
    db.upsert_job(_offer("a"))
    assert db.mark_seen("a", NOW)
    assert db.mark_seen("a", NOW + timedelta(days=1))
    assert _seen(db, "a") == NOW
    assert not db.mark_seen("unknown", NOW)


def test_marking_several_counts_only_the_new_ones(db: Storage) -> None:
    ids = [f"o{i}" for i in range(1200)]   # more than one SQL statement can name
    db.upsert_jobs_batch([_offer(i) for i in ids])
    db.mark_seen("o0", NOW - timedelta(days=1))
    assert db.mark_all_seen(ids, NOW) == 1199
    assert _seen(db, "o0") == NOW - timedelta(days=1)
    assert _seen(db, "o1199") == NOW
    assert db.mark_all_seen([], NOW) == 0


def test_a_status_marks_the_offer_seen(db: Storage) -> None:
    db.upsert_jobs_batch([_offer("a"), _offer("b")])
    db.update_application_status("a", "to_apply")
    first = _seen(db, "a")
    assert first is not None
    db.update_application_status("a", None)
    assert _seen(db, "a") == first
    db.update_application_status("b", None)   # clearing a status that was never set says nothing
    assert _seen(db, "b") is None


def test_erase_makes_every_offer_new_again(db: Storage) -> None:
    db.upsert_jobs_batch([_offer("a"), _offer("b")])
    db.mark_seen("a", NOW)
    db.update_application_status("b", "applied")
    assert db.erase_activity() == {"application_statuses": 1, "reports": 0}
    assert (_seen(db, "a"), _seen(db, "b")) == (None, None)


# ---- the first start after the update ---------------------------------------------------------


def _insert(path: Path, jid: str, *, first_seen_days: float | None, discovered_days: float) -> None:
    now = datetime.now(UTC)
    first = None if first_seen_days is None else (now - timedelta(days=first_seen_days)).isoformat()
    conn = sqlite3.connect(str(path))
    with conn:
        conn.execute(
            "INSERT INTO jobs (id, source, canonical_url, title, content_hash, discovered_at, first_seen_at) "
            "VALUES (?, 'indeed', 'https://example.test', 'Dev', '', ?, ?)",
            (jid, (now - timedelta(days=discovered_days)).isoformat(), first))
    conn.close()


@pytest.fixture
def old_db(tmp_path: Path) -> Path:
    """A database from before the seen date."""
    path = tmp_path / "jobs.db"
    _open(path).close()
    conn = sqlite3.connect(str(path))
    with conn:
        conn.execute("ALTER TABLE jobs DROP COLUMN seen_at")
        conn.execute("DELETE FROM db_migrations WHERE name = 'mark_old_offers_seen'")
    conn.close()
    return path


def test_first_start_marks_only_offers_older_than_7_days(old_db: Path) -> None:
    _insert(old_db, "old", first_seen_days=8, discovered_days=0)      # found again today: still an old offer
    _insert(old_db, "recent", first_seen_days=6, discovered_days=0)
    _insert(old_db, "undated-old", first_seen_days=None, discovered_days=8)
    _insert(old_db, "undated-recent", first_seen_days=None, discovered_days=6)
    storage = _open(old_db)
    try:
        assert {j for j in ("old", "recent", "undated-old", "undated-recent") if _seen(storage, j)} == {
            "old", "undated-old"}
        raw = storage._get_conn().execute("SELECT seen_at FROM jobs WHERE id = 'old'").fetchone()[0]
        assert raw == seen_text(datetime.fromisoformat(raw))   # the format mark_seen writes
    finally:
        storage.close()


def test_the_first_start_rule_runs_once(old_db: Path) -> None:
    _open(old_db).close()
    _insert(old_db, "late", first_seen_days=8, discovered_days=8)
    storage = _open(old_db)
    try:
        assert _seen(storage, "late") is None
    finally:
        storage.close()
