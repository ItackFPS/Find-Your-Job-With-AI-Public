"""Offers the person has not opened yet ("Nouveautés", docs/design/2026-12-23-triage-design.md).

``jobs.seen_at`` is set when an offer is opened or given an application status. It only drives what
the list shows: it never changes a score, an order or what a search keeps.

Temporary databases only.
"""

from __future__ import annotations

import sqlite3
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from src.models.job import Job
from src.storage.runs import RunStorage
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


# ---- the API ----------------------------------------------------------------------------------


@pytest.fixture
def api(isolated_app):  # noqa: ANN001, ANN201
    from fastapi.testclient import TestClient

    cfg = Path(isolated_app.state.config_dir)
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "sources.yaml").write_text("sources:\n  - {name: alpha, type: alpha, active: true}\n", encoding="utf-8")
    client = TestClient(isolated_app)
    client.db = isolated_app.state.db_path
    return client


def _store(api: Any, *ids: str, first_seen: datetime | None = None, **extra: Any) -> None:
    storage = Storage(db_path=api.db)
    storage.init_db()
    storage.upsert_jobs_batch([
        Job(id=i, source="alpha", source_job_id=i, title=f"Offre {i}", content_hash=f"h-{i}",
            canonical_url=f"https://example.test/{i}", first_seen_at=first_seen, **{"countries": ["France"], **extra})
        for i in ids])
    storage.close()


def _run(api: Any, run_id: str, scores: dict[str, float]) -> None:
    runs = RunStorage(db_path=api.db)
    runs.init_db()
    runs.create_run(run_id)
    runs.store_job_scores(run_id, [{"job_id": j, "deterministic_score": v, "semantic_score": v, "final_score": v,
                                    "score_breakdown": {}} for j, v in scores.items()])
    runs.complete_run(run_id, {})
    runs.close()


def _ids(api: Any, **params: Any) -> list[str]:
    response = api.get("/api/jobs", params=params)
    assert response.status_code == 200, response.text
    return [j["id"] for j in response.json()]


def _count(api: Any, **params: Any) -> int:
    return api.get("/api/jobs/count", params=params).json()["count"]


def _now() -> str:
    return datetime.now(UTC).isoformat()


@pytest.mark.parametrize("with_run", [True, False])
def test_new_only_lists_unseen_offers_and_count_agrees(api: Any, with_run: bool) -> None:
    _store(api, "a", "b", "c")
    _store(api, "be", countries=["Belgique"])
    if with_run:
        _run(api, "r1", {"a": .9, "b": .8, "c": .7, "be": .6})
    assert api.put("/api/jobs/b/seen").status_code == 204
    for extra, expected in (({}, {"a", "c", "be"}), ({"country": "France"}, {"a", "c"}), ({"q": "offre"}, {"a", "c", "be"}),
                            ({"q": "offre", "country": "France"}, {"a", "c"})):
        assert set(_ids(api, new_only=True, **extra)) == expected, extra
        assert _count(api, new_only=True, **extra) == len(expected), extra
    facets = api.get("/api/jobs/countries", params={"new_only": True}).json()
    assert facets["total"] == 3 and {f["name"]: f["count"] for f in facets["facets"]} == {"France": 2, "Belgique": 1}
    assert {j["id"]: j["is_new"] for j in api.get("/api/jobs").json()} == {"a": True, "b": False, "c": True, "be": True}
    assert api.get("/api/jobs/b").json()["is_new"] is False


def test_opened_at_keeps_offers_seen_since(api: Any) -> None:
    _store(api, "a", "b", "c")
    _run(api, "r1", {"a": .9, "b": .8, "c": .7})
    api.put("/api/jobs/a/seen")
    time.sleep(0.01)
    opened = _now()
    api.put("/api/jobs/b/seen")
    assert _ids(api, new_only=True) == ["c"]
    for extra in ({}, {"q": "offre"}):
        assert set(_ids(api, new_only=True, opened_at=opened, **extra)) == {"b", "c"}
        assert _count(api, new_only=True, opened_at=opened, **extra) == 2


def test_pages_skip_and_repeat_nothing_while_marking(api: Any) -> None:
    ids = [f"o{i:03}" for i in range(120)]
    _store(api, *ids)
    _run(api, "r1", {j: 0.9 - i / 1000 for i, j in enumerate(ids)})
    opened, seen = _now(), []
    for offset in (0, 50, 100):
        page = _ids(api, new_only=True, opened_at=opened, limit=50, offset=offset)
        seen += page
        storage = Storage(db_path=api.db)
        storage.mark_all_seen(page, datetime.now(UTC))
        storage.close()
    assert seen == ids
    assert _count(api, new_only=True) == 0


def test_an_unknown_offer_cannot_be_seen(api: Any) -> None:
    _store(api, "a")
    assert api.put("/api/jobs/zzz/seen").status_code == 404


def test_mark_all_leaves_lower_tiers_new(api: Any) -> None:
    _store(api, "high", "low")
    _run(api, "r1", {"high": .9, "low": .1})
    answer = api.post("/api/jobs/seen", json={"stored_before": _now(), "min_tier": "relevant"})
    assert (answer.status_code, answer.json()) == (200, {"marked": 1})
    assert _ids(api, new_only=True) == ["low"]


def test_mark_all_leaves_offers_stored_later_new(api: Any) -> None:
    now = datetime.now(UTC)
    _store(api, "before", first_seen=now - timedelta(hours=1))
    _store(api, "after", first_seen=now + timedelta(hours=1))
    _run(api, "r1", {"before": .9, "after": .8})
    api.post("/api/jobs/seen", json={"stored_before": _now(), "min_tier": "relevant"})
    assert _ids(api, new_only=True) == ["after"]


def test_mark_all_is_refused_when_a_search_finished_since(api: Any) -> None:
    _store(api, "a")
    opened = _now()
    time.sleep(0.01)
    _run(api, "r1", {"a": .9})
    assert api.post("/api/jobs/seen", json={"stored_before": opened, "min_tier": "relevant"}).status_code == 409
    assert _ids(api, new_only=True) == ["a"]


def test_seeing_offers_changes_no_score_and_no_order(api: Any) -> None:
    _store(api, "a", "b", "c")
    _run(api, "r1", {"a": .7, "b": .9, "c": .8})

    def listed() -> list[tuple[str, float]]:
        return [(j["id"], j["score"]["final_score"]) for j in api.get("/api/jobs").json()]

    before = listed()
    api.put("/api/jobs/b/seen")
    api.post("/api/jobs/seen", json={"stored_before": _now(), "min_tier": "low_priority"})
    assert listed() == before
    assert _count(api, new_only=True) == 0


def test_bad_input_is_refused(api: Any) -> None:
    assert api.get("/api/jobs", params={"new_only": True, "opened_at": "2026-12-24T08:00:00"}).status_code == 422
    for body in ({"stored_before": "2026-12-24T08:00:00", "min_tier": "relevant"},
                 {"stored_before": _now(), "min_tier": "best"}, {"min_tier": "relevant"}):
        assert api.post("/api/jobs/seen", json=body).status_code == 422, body
