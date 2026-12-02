"""One list, one count, one score (issue #253): the list, its count, its country facets, the
Dashboard and the list status agree; scores come from the run that orders the list; saved and
tracked offers stay reachable; turning a source off or on acts at once. Temporary databases."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.models.job import Job
from src.storage.runs import RunStorage
from src.storage.sqlite import Storage


def _sources(cfg: Path, beta: bool = True) -> None:
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "sources.yaml").write_text(
        "sources:\n  - {name: alpha, type: alpha, active: true}\n"
        f"  - {{name: beta, type: beta, active: {str(beta).lower()}}}\n", encoding="utf-8")


def _jobs(db: str, specs: list[tuple[str, str, list[str]]]) -> None:
    s = Storage(db_path=db)
    s.init_db()
    for job_id, source, countries in specs:
        s.upsert_job(Job(id=job_id, source=source, title=f"Offre {job_id}", sources=[source], countries=countries))
    s.close()


def _run(db: str, run_id: str, scores: dict[str, float], status: str = "completed",
         stats: dict[str, Any] | None = None) -> None:
    rs = RunStorage(db_path=db)
    rs.init_db()
    rs.create_run(run_id)
    rs.store_job_scores(run_id, [{"job_id": j, "deterministic_score": v, "semantic_score": v, "final_score": v,
                                  "score_breakdown": {}} for j, v in scores.items()])
    if status == "completed":
        rs.complete_run(run_id, stats or {})
    elif status == "failed":
        rs.fail_run(run_id, "boom", stats or {})
    rs.close()
    time.sleep(0.01)                       # distinct started_at


@pytest.fixture
def api(isolated_app):  # noqa: ANN001, ANN201
    _sources(Path(isolated_app.state.config_dir))
    return TestClient(isolated_app), isolated_app.state.db_path


def _pages(client: TestClient, limit: int, **params: Any) -> list[dict[str, Any]]:
    out, offset = [], 0
    while True:
        page = client.get("/api/jobs", params={**params, "limit": limit, "offset": offset}).json()
        out.extend(page)
        if len(page) < limit:
            return out
        offset += limit


def test_list_count_facets_dashboard_and_status_agree(api) -> None:  # noqa: ANN001
    client, db = api
    _jobs(db, [("a1", "alpha", ["France"]), ("a2", "alpha", ["France", "Belgique"]), ("a3", "alpha", []),
               ("b1", "beta", ["France"]), ("x1", "remoteok", ["France"]), ("i1", "indeed", ["France"]),
               ("e1", "alpha", ["France"])])
    s = Storage(db_path=db)
    s.set_reported_expired("e1", True, datetime.now(UTC))
    s.close()
    _run(db, "r1", {"a1": .9, "a2": .8, "a3": .7, "b1": .6, "x1": .5, "i1": .4, "e1": .3})
    assert client.post("/api/jobs/a3/feedback", json={"type": "hidden"}).status_code == 201

    listed = _pages(client, 2)
    ids = [j["id"] for j in listed]
    # hidden a3, expired e1, retired source x1, indeed (switched off: not chosen) all left out
    assert ids == ["a1", "a2", "b1"]
    assert client.get("/api/jobs/count").json()["count"] == 3
    countries = client.get("/api/jobs/countries").json()
    assert countries["total"] == 3
    assert {f["name"]: f["count"] for f in countries["facets"]} == {"France": 3, "Belgique": 1}
    assert client.get("/api/dashboard").json()["listed_total"] == 3
    status = client.get("/api/jobs/list-status").json()
    assert status["listed"] == 3 and status["visible_run_id"] == "r1"
    assert status["hidden_by_user"] == 1
    assert status["source_off"] == {"indeed": 1, "remoteok": 1}
    assert status["expired"] == {"user_report": 1}


def test_hiding_an_offer_without_a_content_hash_hides_only_it(api) -> None:  # noqa: ANN001
    client, db = api
    _jobs(db, [("a1", "alpha", []), ("a2", "alpha", [])])          # stored with content_hash ""
    _run(db, "r1", {"a1": 0.9, "a2": 0.8})
    assert client.post("/api/jobs/a1/feedback", json={"type": "hidden"}).status_code == 201
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a2"]


def test_tied_scores_page_without_duplicates_or_gaps(api) -> None:  # noqa: ANN001
    client, db = api
    _jobs(db, [(f"t{i}", "alpha", []) for i in range(7)])
    _run(db, "r1", {f"t{i}": 0.5 for i in range(7)})
    whole = [j["id"] for j in client.get("/api/jobs", params={"limit": 50}).json()]
    paged = [j["id"] for j in _pages(client, 3)]
    assert paged == whole and len(set(paged)) == 7
    assert whole == sorted(whole)          # ties broken by id: stable across queries


def test_the_score_shown_is_the_visible_runs(api) -> None:  # noqa: ANN001
    client, db = api
    _jobs(db, [("a1", "alpha", [])])
    _run(db, "good", {"a1": 0.9})
    _run(db, "down", {"a1": 0.1}, stats={"outcome": "no_successful_source"})
    _run(db, "running", {"a1": 0.2}, status="running")
    job = client.get("/api/jobs").json()[0]
    assert job["score"]["final_score"] == pytest.approx(0.9)
    assert client.get("/api/jobs/list-status").json()["previous_list_kept"] is False  # latest is running
    s = RunStorage(db_path=db)
    s.fail_run("running", "boom")
    s.close()
    status = client.get("/api/jobs/list-status").json()
    assert status["visible_run_id"] == "good" and status["previous_list_kept"] is True


def test_saved_and_tracked_offers_stay_reachable(api) -> None:  # noqa: ANN001
    client, db = api
    _jobs(db, [("a1", "alpha", []), ("old", "alpha", []), ("i1", "indeed", []), ("b1", "beta", [])])
    _run(db, "r1", {"a1": 0.9, "b1": 0.8})                 # "old" and "i1" are not in the visible run
    assert client.post("/api/jobs/old/feedback", json={"type": "saved"}).status_code == 201
    assert client.patch("/api/jobs/i1/application-status", json={"application_status": "applied"}).status_code == 200
    assert client.patch("/api/jobs/b1/application-status", json={"application_status": "interview"}).status_code == 200
    s = Storage(db_path=db)
    s.set_reported_expired("old", True, datetime.now(UTC))
    s.close()

    saved = {j["id"]: j for j in client.get("/api/jobs", params={"saved_only": True}).json()}
    assert set(saved) == {"old"} and saved["old"]["status"] == "expired"
    tracked = {j["id"]: j for j in client.get("/api/jobs", params={"tracked_only": True}).json()}
    assert set(tracked) == {"i1", "b1"}
    assert tracked["i1"]["source_off"] is True and tracked["b1"]["source_off"] is False
    assert client.get("/api/jobs/count", params={"tracked_only": True}).json()["count"] == 2

    _sources(Path(client.app.state.config_dir), beta=False)  # b1's source off: still tracked
    tracked = {j["id"]: j for j in client.get("/api/jobs", params={"tracked_only": True}).json()}
    assert tracked["b1"]["source_off"] is True
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1", "b1"]   # tracked: listed (D1)


def test_turning_a_source_off_and_on_acts_at_once(api) -> None:  # noqa: ANN001
    client, db = api
    _jobs(db, [("a1", "alpha", []), ("b1", "beta", []), ("b2", "beta", [])])
    _run(db, "r1", {"a1": 0.9, "b1": 0.8, "b2": 0.7})
    cfg = Path(client.app.state.config_dir)
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1", "b1", "b2"]
    _sources(cfg, beta=False)
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1"]
    assert client.get("/api/jobs/list-status").json()["source_off"] == {"beta": 2}
    _sources(cfg, beta=True)
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1", "b1", "b2"]


def test_a_source_turned_back_on_shows_its_offers_without_a_run(api) -> None:  # noqa: ANN001
    """#253 review: offers of a source that was off during the visible run come back the moment
    the source is on again, from their last completed score, merged by score."""
    client, db = api
    cfg = Path(client.app.state.config_dir)
    _jobs(db, [("a1", "alpha", ["France"]), ("a2", "alpha", []), ("b1", "beta", ["France"]), ("b2", "beta", [])])
    _run(db, "r0", {"a1": 0.9, "a2": 0.5, "b1": 0.7, "b2": 0.3})          # both sources on
    _sources(cfg, beta=False)
    _run(db, "r1", {"a1": 0.9, "a2": 0.5}, stats={"sources_off": ["beta", "jobicy"]})  # beta not evaluated
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1", "a2"]

    _sources(cfg, beta=True)                                               # no run in between
    listed = client.get("/api/jobs").json()
    assert [j["id"] for j in listed] == ["a1", "b1", "a2", "b2"]           # merged by score
    assert {j["id"]: j["score"]["final_score"] for j in listed}["b1"] == pytest.approx(0.7)
    assert client.get("/api/jobs/count").json()["count"] == 4
    assert client.get("/api/jobs/countries").json()["total"] == 4
    assert client.get("/api/dashboard").json()["listed_total"] == 4
    status = client.get("/api/jobs/list-status").json()
    assert status["restored_by_source"] == {"beta": 2} and status["listed"] == 4
    assert [j["id"] for j in client.get("/api/jobs", params={"min_tier": "strong"}).json()] \
        == [j["id"] for j in listed if j["score"]["final_score"] >= 0.7]

    _sources(cfg, beta=False)                                              # and off again, at once
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1", "a2"]
    assert client.get("/api/jobs/list-status").json()["restored_by_source"] == {}


def test_only_offers_the_run_did_not_evaluate_are_restored(api) -> None:  # noqa: ANN001
    client, db = api
    cfg = Path(client.app.state.config_dir)
    _jobs(db, [("a1", "alpha", []), ("a9", "alpha", []), ("b1", "beta", []), ("b2", "beta", []), ("b3", "beta", [])])
    s = Storage(db_path=db)
    s.init_db()
    conn = s._get_conn()
    conn.execute("UPDATE jobs SET content_hash = 'same' WHERE id IN ('a1', 'b2')")   # b2 duplicates a1
    conn.commit()
    s.set_reported_expired("b3", True, datetime.now(UTC))
    s.close()
    _run(db, "r0", {"a1": 0.9, "a9": 0.8, "b1": 0.7, "b2": 0.6, "b3": 0.5})
    _sources(cfg, beta=False)
    # alpha was on: the run evaluated a9 and dropped it (the profile rejects it now)
    _run(db, "r1", {"a1": 0.9}, stats={"sources_off": ["beta"]})
    _sources(cfg, beta=True)
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1", "b1"]   # not a9, b2 (duplicate), b3 (expired)


def test_a_run_recorded_without_sources_off_restores_nothing(api) -> None:  # noqa: ANN001
    client, db = api
    _jobs(db, [("a1", "alpha", []), ("b1", "beta", [])])
    _run(db, "r0", {"a1": 0.9, "b1": 0.7})
    _run(db, "r1", {"a1": 0.9})                                            # older run: no sources_off
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1"]


def test_an_offer_rejected_after_its_last_score_is_not_restored(api) -> None:  # noqa: ANN001
    """An offer scored long ago, then rejected by a later run (the profile changed), stays out
    when its source comes back: its latest evaluation is the rejection."""
    client, db = api
    cfg = Path(client.app.state.config_dir)
    _jobs(db, [("a1", "alpha", []), ("b1", "beta", []), ("b2", "beta", [])])
    _run(db, "r0", {"a1": 0.9, "b1": 0.7, "b2": 0.6})
    _run(db, "r1", {"a1": 0.9, "b1": 0.7})                                 # b2 rejected in r1
    rs = RunStorage(db_path=db)
    rs.store_rejections("r1", [{"job_id": "b2", "rejection_stage": "filter", "rejection_detail": "seniority",
                                "title": "", "company": "", "location": "", "source": "beta"}])
    rs.close()
    _sources(cfg, beta=False)
    _run(db, "r2", {"a1": 0.9}, stats={"sources_off": ["beta"]})
    _sources(cfg, beta=True)
    assert [j["id"] for j in client.get("/api/jobs").json()] == ["a1", "b1"]


def test_list_status_counts_carried_offers_among_the_listed_ones(api) -> None:  # noqa: ANN001
    """Carried = listed now but not collected during the visible run (last sighting older than
    it), not every offer the run took in (most of which the filters may have dropped)."""
    client, db = api
    _jobs(db, [("a1", "alpha", []), ("a2", "alpha", []), ("b1", "beta", [])])
    s = Storage(db_path=db)
    s.init_db()
    s.record_provenance([s.get_job_by_id("a2"), s.get_job_by_id("b1")], datetime(2026, 1, 1, tzinfo=UTC))
    s.close()
    rs = RunStorage(db_path=db)
    rs.init_db()
    rs.create_run("r1")
    rs.store_job_scores("r1", [{"job_id": j, "deterministic_score": .5, "semantic_score": .5, "final_score": v,
                                "score_breakdown": {}} for j, v in (("a1", .9), ("a2", .8), ("b1", .7))])
    s = Storage(db_path=db)
    s.record_provenance([s.get_job_by_id("a1")], datetime.now(UTC))       # a1 collected during r1
    s.close()
    rs.complete_run("r1", {"carried_by_source": {"alpha": 40, "beta": 9}})  # what entered the run
    rs.close()
    status = client.get("/api/jobs/list-status").json()
    assert status["listed"] == 3
    assert status["carried_by_source"] == {"alpha": 1, "beta": 1}           # a2, b1; not the run's 49


def test_the_dashboard_and_run_api_carry_the_run_outcome(api) -> None:  # noqa: ANN001
    """The run's outcome, incomplete sources and carried counts reach the screens (they were
    declared on RunStats but never copied, so the Today card never showed an outcome)."""
    client, db = api
    _jobs(db, [("a1", "alpha", [])])
    stats = {"outcome": "partial", "stored_new": 0, "post_seconds": 1.5, "carried": 3,
             "carried_by_source": {"alpha": 3}, "incomplete_sources": {"beta": "suspect_empty"},
             "sources_off": ["jobicy"], "by_source": {"beta": {"status": "completed", "collected": 0,
                                                              "accepted": 0, "errors": 0, "suspect_empty": True}}}
    _run(db, "r1", {"a1": 0.9}, stats=stats)
    run = client.get("/api/dashboard").json()["latest_run"]["stats"]
    assert run["outcome"] == "partial" and run["stored_new"] == 0 and run["post_seconds"] == 1.5
    assert run["incomplete_sources"] == {"beta": "suspect_empty"} and run["carried"] == 3
    assert run["by_source"]["beta"]["suspect_empty"] is True
    assert client.get("/api/pipeline/runs/r1").json()["stats"]["outcome"] == "partial"


# ── Issue #325: the counts compute the listed offers once, with the same numbers ──────────────

_CITIES = ["Toulon (83)", "Lyon (69)", "Paris (75)", "Bruxelles", ""]


def _many(db: str, n: int, *, with_run: bool = True) -> list[str]:
    """``n`` offers over several sources (indeed: switched off), countries and departments, two
    titles for the text search; scored in one completed run from 0.95 down (some below relevant)."""
    s = Storage(db_path=db)
    s.init_db()
    ids: list[str] = []
    jobs = []
    for i in range(n):
        job_id = f"j{i:04d}"
        source = ("alpha", "beta", "indeed")[i % 3]
        city = _CITIES[i % len(_CITIES)]
        countries = ["Belgique"] if city == "Bruxelles" else ([] if not city else ["France"])
        title = "Développeur logiciel" if i % 2 else "Comptable confirmé"
        jobs.append(Job(id=job_id, source=source, title=f"{title} {i}", sources=[source], location=city,
                        countries=countries, remote=bool(i % 4 == 0), content_hash=f"h{i}"))
        ids.append(job_id)
    s.upsert_jobs_batch(jobs)
    s.close()
    if with_run:
        _run(db, "r1", {j: round(0.95 - 0.5 * k / n, 4) for k, j in enumerate(ids)})
    return ids


def _personalise(client: TestClient, ids: list[str]) -> None:
    for j in ids[3:30:7]:
        assert client.post(f"/api/jobs/{j}/feedback", json={"type": "hidden"}).status_code == 201
    for j in ids[5:40:9]:
        assert client.post(f"/api/jobs/{j}/feedback", json={"type": "saved"}).status_code == 201


def _facets(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in rows:
        if not r["countries"]:
            counts["_worldwide"] = counts.get("_worldwide", 0) + 1
        for c in dict.fromkeys(r["countries"]):
            counts[c] = counts.get(c, 0) + 1
    return counts


def test_counting_the_list_computes_it_once(api, monkeypatch) -> None:  # noqa: ANN001
    """#325: every count endpoint built the list page by page (500 per page), recomputing the
    whole listed set for each page: 1,200 listed offers (indeed's 600 switched off) took three passes."""
    import src.api.routes.jobs as jobs_routes

    client, db = api
    _many(db, 1800)
    calls: list[int] = []
    real = jobs_routes._get_jobs_filtered

    def spy(*args: Any, **kwargs: Any) -> list:
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(jobs_routes, "_get_jobs_filtered", spy)
    for url in ("/api/dashboard", "/api/jobs/count", "/api/jobs/countries", "/api/jobs/list-status"):
        calls.clear()
        assert client.get(url).status_code == 200
        assert len(calls) == 1, url


def test_counts_equal_the_pages_across_filters(api) -> None:  # noqa: ANN001
    client, db = api
    ids = _many(db, 1200)
    _personalise(client, ids)
    filter_sets: list[dict[str, Any]] = [
        {}, {"min_tier": "relevant"}, {"source": "beta"}, {"country": "Belgique"},
        {"country": "France", "department": "83"}, {"q": "Développeur"}, {"saved_only": True},
        {"include_hidden": True},
    ]
    for params in filter_sets:
        listed = _pages(client, 500, **params)
        assert len({r["id"] for r in listed}) == len(listed), params
        assert client.get("/api/jobs/count", params=params).json()["count"] == len(listed), params
        if "country" not in params and "department" not in params and "include_hidden" not in params:
            countries = client.get("/api/jobs/countries", params=params).json()
            assert countries["total"] == len(listed), params
            assert {f["name"]: f["count"] for f in countries["facets"]} == _facets(listed), params
    whole = _pages(client, 500)
    assert 0 < len(whole) < 1200
    assert client.get("/api/dashboard").json()["listed_total"] == len(whole)
    assert client.get("/api/jobs/list-status").json()["listed"] == len(whole)


def test_no_run_fallback_counts_every_offer(api) -> None:  # noqa: ANN001
    client, db = api
    _many(db, 1200, with_run=False)
    listed = _pages(client, 500)
    assert len({r["id"] for r in listed}) == len(listed) == 800          # indeed: switched off
    assert client.get("/api/jobs/count").json()["count"] == len(listed)
    assert client.get("/api/jobs/countries").json()["total"] == len(listed)
    assert client.get("/api/dashboard").json()["listed_total"] == len(listed)
    by_dept = _pages(client, 500, country="France", department="69")
    assert client.get("/api/jobs/count", params={"country": "France", "department": "69"}).json()["count"] \
        == len(by_dept) > 0


def test_dashboard_reads_the_run_state_last(api, monkeypatch) -> None:  # noqa: ANN001
    """#283: the run state was read before the (slow) listing count, so a run that ended during
    the count was still reported as running until the next poll."""
    import src.api.routes.jobs as jobs_routes

    client, _db = api

    class _Runner:
        running = True

        def is_running(self) -> bool:
            return self.running

        def current_run_id(self) -> str | None:
            return "r1" if self.running else None

    runner = _Runner()
    monkeypatch.setitem(client.app.state._state, "runner", runner)
    real = jobs_routes._all_listed

    def listing_while_the_run_ends(*args: Any, **kwargs: Any) -> list:
        runner.running = False
        return real(*args, **kwargs)

    monkeypatch.setattr(jobs_routes, "_all_listed", listing_while_the_run_ends)
    body = client.get("/api/dashboard").json()
    assert body["is_running"] is False
    assert body["current_run_id"] is None
