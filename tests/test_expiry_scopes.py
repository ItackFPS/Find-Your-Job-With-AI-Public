"""Issue #287: expiry counts a miss only within the listing scope that was read completely.

A scope is one listing a collector reads (a Greenhouse board, a Lever site, a SmartRecruiters
company or country, a France Travail query). Each offer's provenance records the scopes that found
it at its latest sighting; an unseen offer counts a miss only when one of them was read completely
this run. An offer whose board or query was removed is carried and turns stale instead. Offers
recorded before #287 (no scopes) and sources whose collector reports none keep the per-source rule.

Temporary databases only.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.models.job import Job
from src.storage.sqlite import Storage

NOW = datetime(2026, 12, 4, 8, 0, tzinfo=UTC)


def _storage(path: Path) -> Storage:
    Storage._initialized_paths.discard(str(path.resolve()))
    s = Storage(db_path=str(path))
    s.init_db()
    return s


def _job(job_id: str, source: str = "greenhouse", scopes: list[str] | None = None) -> Job:
    return Job(id=job_id, source=source, title=f"Offre {job_id}", sources=[source],
               listing_scopes={source: scopes} if scopes is not None else {})


def _stored(s: Storage, *jobs: Job, when: datetime = NOW) -> None:
    for job in jobs:
        s.upsert_job(job)
    s.record_provenance(list(jobs), when)


def _scopes(s: Storage, job_id: str, source: str = "greenhouse") -> str | None:
    row = s._get_conn().execute(
        "SELECT scopes FROM job_provenance WHERE job_id = ? AND source = ?", (job_id, source)).fetchone()
    return row[0]


def _missed(s: Storage, job_id: str) -> int:
    return s._get_conn().execute("SELECT missed_runs FROM jobs WHERE id = ?", (job_id,)).fetchone()[0]


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

def test_provenance_records_the_scopes_of_the_latest_sighting(tmp_path: Path) -> None:
    s = _storage(tmp_path / "jobs.db")
    _stored(s, _job("j1", scopes=["beta"]))
    assert _scopes(s, "j1") == '["beta"]'
    _stored(s, _job("j1", scopes=["alpha", "alpha"]))                  # replaced, not accumulated
    assert _scopes(s, "j1") == '["alpha"]'
    _stored(s, _job("j1"))                                              # no scopes: kept
    assert _scopes(s, "j1") == '["alpha"]'
    _stored(s, _job("j2", scopes=[]))                                   # empty: NULL, never '[]'
    assert _scopes(s, "j2") is None
    s.close()


def test_a_miss_counts_only_when_a_recorded_scope_was_read_completely(tmp_path: Path) -> None:
    s = _storage(tmp_path / "jobs.db")
    _stored(s, _job("a", scopes=["alpha"]), _job("b", scopes=["beta"]))
    out = s.apply_expiry(set(), {"greenhouse"}, NOW, 3, complete_scopes={"greenhouse": {"alpha"}})
    assert out["missed"] == 1
    assert (_missed(s, "a"), _missed(s, "b")) == (1, 0)
    s.close()


def test_an_offer_found_by_several_scopes_counts_when_any_is_complete(tmp_path: Path) -> None:
    s = _storage(tmp_path / "jobs.db")
    _stored(s, _job("ab", scopes=["a", "b"]))
    s.apply_expiry(set(), {"greenhouse"}, NOW, 3, complete_scopes={"greenhouse": {"b"}})
    assert _missed(s, "ab") == 1
    s.close()


def test_an_offer_recorded_before_the_fix_keeps_source_level_counting(tmp_path: Path) -> None:
    s = _storage(tmp_path / "jobs.db")
    _stored(s, _job("old"))                                             # no scopes recorded
    assert _scopes(s, "old") is None
    s.apply_expiry(set(), {"greenhouse"}, NOW, 3, complete_scopes={"greenhouse": {"alpha"}})
    assert _missed(s, "old") == 1
    s.close()


def test_a_source_without_reported_scopes_counts_per_source(tmp_path: Path) -> None:
    s = _storage(tmp_path / "jobs.db")
    _stored(s, _job("b", scopes=["beta"]))
    s.apply_expiry(set(), {"greenhouse"}, NOW, 3, complete_scopes={"lever": {"x"}})
    assert _missed(s, "b") == 1
    s.apply_expiry(set(), {"greenhouse"}, NOW, 3, complete_scopes=None)
    assert _missed(s, "b") == 2
    s.apply_expiry(set(), {"greenhouse"}, NOW, 3)
    assert _missed(s, "b") == 3
    s.close()


def test_invalid_scopes_fall_back_to_source_level(tmp_path: Path) -> None:
    s = _storage(tmp_path / "jobs.db")
    _stored(s, _job("bad", scopes=["beta"]))
    s._get_conn().execute("UPDATE job_provenance SET scopes = 'not json' WHERE job_id = 'bad'")
    s._get_conn().commit()
    s.apply_expiry(set(), {"greenhouse"}, NOW, 3, complete_scopes={"greenhouse": {"alpha"}})
    assert _missed(s, "bad") == 1
    s.close()


def test_an_offer_of_a_removed_scope_is_carried_until_stale(tmp_path: Path) -> None:
    s = _storage(tmp_path / "jobs.db")
    _stored(s, _job("a", scopes=["alpha"]), _job("b", scopes=["beta"]))
    for i in range(1, 4):
        s.apply_expiry({"a"}, {"greenhouse"}, NOW + timedelta(hours=i), 3,
                       complete_scopes={"greenhouse": {"alpha"}})
    job = s.get_job_by_id("b")
    assert job is not None and job.status == "active" and _missed(s, "b") == 0
    later = NOW + timedelta(days=31)
    s.apply_expiry({"a"}, {"greenhouse"}, later, 3, complete_scopes={"greenhouse": {"alpha"}},
                   stale_before=later - timedelta(days=30))
    job = s.get_job_by_id("b")
    assert job is not None and (job.status, job.expiry_reason) == ("expired", "stale")
    assert json.loads(_scopes(s, "b") or "null") == ["beta"]
    s.close()


# ---------------------------------------------------------------------------
# Pipeline: which scopes count
# ---------------------------------------------------------------------------

def test_complete_scopes_by_source() -> None:
    from src.pipeline.orchestrator import complete_scopes_by_source

    by_source = {
        "greenhouse": {"complete_scopes": ["alpha", "beta"]},
        "lever": {"complete_scopes": []},
        "board": {},                                            # reports no scopes
        "france-travail": {"complete_scopes": ["data"]},        # not counting this run
        "odd": {"complete_scopes": "alpha"},                    # not a list
    }
    assert complete_scopes_by_source(by_source, {"greenhouse", "lever", "board", "odd"}) == {
        "greenhouse": {"alpha", "beta"}, "lever": set()}
