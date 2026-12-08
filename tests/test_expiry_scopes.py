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

import pytest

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


# ---------------------------------------------------------------------------
# Regression (the issue's scenario): a scope removed from the configuration
# ---------------------------------------------------------------------------
#
# Fixture rule: within one source no two offers share title + description (intra-source dedup
# collapses an equal content hash), nor company + title + location + type (tier 3).

def _title(n: int) -> str:
    return f"Développeur Python {n}"


def _description(n: int) -> str:
    return f"Python, FastAPI, SQL. CDI à Lyon. Poste {n}."


def _response(body: object, headers: dict[str, str] | None = None):
    from unittest.mock import MagicMock

    import httpx

    resp = MagicMock(spec=httpx.Response)
    resp.status_code = 200
    resp.is_success = True
    resp.json.return_value = body
    resp.text = json.dumps(body)
    resp.raise_for_status.return_value = None
    resp.headers = headers or {}
    return resp


def _france_travail(listing: dict[str, list[int]], scopes: list[str], monkeypatch):
    import httpx

    from src.collectors.france_travail import FranceTravailCollector

    def get(*_a, **kw):
        offers = [{"id": f"FT{n}", "intitule": _title(n), "description": _description(n),
                   "lieuTravail": {"libelle": "69 - Lyon"}, "entreprise": {"nom": "Acme"},
                   "typeContrat": "CDI", "competences": []} for n in listing[kw["params"]["motsCles"]]]
        return _response({"resultats": offers},
                         {"Content-Range": f"offres 0-{len(offers) - 1}/{len(offers)}"})

    token = _response({"access_token": "t", "token_type": "Bearer", "expires_in": 1440})
    monkeypatch.setattr(httpx.Client, "post", lambda *_a, **_k: token)
    monkeypatch.setattr(httpx.Client, "get", get)
    return FranceTravailCollector({"client_id": "id", "client_secret": "secret", "discovery_queries": scopes,
                                   "rate_limit_rps": 0.0, "max_workers": 1}).collect()


# collector, source name, scope A, scope B (removed after the first run)
_CASES = {
    "france_travail": (_france_travail, "france-travail", "data", "python"),
}


def _run_once(s: Storage, collect, name: str, listing, scopes, when: datetime, monkeypatch) -> list[Job]:
    from src.pipeline.deduplicate import deduplicate_jobs
    from src.pipeline.normalize import normalize_jobs
    from src.pipeline.orchestrator import collection_status, complete_scopes_by_source, sources_counting_misses

    result = collect(listing, scopes, monkeypatch)
    jobs = normalize_jobs(name, result.jobs)
    kept, _ = deduplicate_jobs(jobs)
    s.upsert_jobs_batch(kept)
    s.record_provenance(kept, when)
    row = {"status": collection_status(len(jobs), len(result.errors)), "collected": len(jobs),
           "listing_complete": result.listing_complete}
    if isinstance(result.complete_scopes, list):
        row["complete_scopes"] = sorted(set(result.complete_scopes))
    by_source = {name: row}
    counting = sources_counting_misses(by_source)
    s.apply_expiry({j.id for j in jobs}, counting, when, 3,
                   complete_scopes=complete_scopes_by_source(by_source, counting))
    return jobs


@pytest.mark.parametrize("case", sorted(_CASES))
def test_an_offer_of_a_removed_scope_does_not_expire(case: str, tmp_path: Path, monkeypatch) -> None:
    """Scope B (a board, a site, a country, a query) still lists offer 3, but the user removes B:
    offer 3 is no longer read, so it gets no miss (it is carried and turns stale later). Offer 2,
    which scope A — read completely — stopped listing, still gets its misses and expires."""
    collect, name, a, b = _CASES[case]
    s = _storage(tmp_path / "jobs.db")
    first = _run_once(s, collect, name, {a: [1, 2], b: [3]}, [a, b], NOW, monkeypatch)
    assert s._get_conn().execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 3     # all stored
    ids = {job.title: job.id for job in first}
    for i in range(1, 4):
        _run_once(s, collect, name, {a: [1], b: [3]}, [a], NOW + timedelta(hours=i), monkeypatch)

    removed = s.get_job_by_id(ids[_title(3)])
    assert removed is not None
    assert (removed.status, _missed(s, removed.id)) == ("active", 0)
    dropped = s.get_job_by_id(ids[_title(2)])
    assert dropped is not None
    assert (dropped.status, dropped.expiry_reason) == ("expired", "not_seen")
    s.close()
