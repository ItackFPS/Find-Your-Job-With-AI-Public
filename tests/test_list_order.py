"""The order of the Offres list: the stored score, less a penalty for old offers (ADR 0040).

Temporary databases only.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from src.models.job import Job
from src.pipeline.list_order import ListOrderConfig, age_penalty, load_list_order_config, order_jobs
from src.storage.runs import RunStorage
from src.storage.sqlite import Storage

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
TODAY = NOW.date()


def _offer(jid: str, days: float | None = None, **extra: Any) -> Job:
    published = None if days is None else NOW - timedelta(days=days)
    return Job(id=jid, source="alpha", source_job_id=jid, title=f"Offre {jid}", content_hash=f"h-{jid}",
               canonical_url=f"https://example.test/{jid}", **{"published_at": published, **extra})


def _order(offers: list[Job], scores: dict[str, float], today: date = TODAY) -> str:
    return "".join(j.id for j in order_jobs(offers, scores, today, ListOrderConfig()))


@pytest.mark.parametrize("age,expected", [
    (None, 0), (-1, 0), (0, 0), (3, 0), (16.5, 0.05), (30, 0.10), (90, 0.10)])
def test_age_penalty(age: float | None, expected: float) -> None:
    assert age_penalty(age, ListOrderConfig()) == pytest.approx(expected)


def test_a_recent_offer_passes_an_older_slightly_better_one() -> None:
    assert _order([_offer("o", 28), _offer("r", 1)], {"o": 0.91, "r": 0.85}) == "ro"


def test_a_much_better_old_offer_stays_first() -> None:
    assert _order([_offer("o", 90), _offer("r", 0)], {"o": 0.91, "r": 0.80}) == "or"


def test_equal_offers_keep_their_order() -> None:
    offers = [_offer(i, 1) for i in "cab"]
    assert _order(offers, dict.fromkeys("cab", 0.8)) == "cab"
    # The penalty is not a rounding game: 0.80 at 30 days equals 0.70 today.
    assert _order([_offer("x", 0), _offer("y", 30)], {"x": 0.70, "y": 0.80}) == "xy"
    assert _order([_offer("y", 30), _offer("x", 0)], {"x": 0.70, "y": 0.80}) == "yx"


def test_an_undated_offer_uses_its_first_sighting() -> None:
    old = _offer("o", None, first_seen_at=NOW - timedelta(days=30))
    unknown = _offer("u", None)
    assert _order([old, unknown], {"o": 0.85, "u": 0.80}) == "uo"


def test_a_date_without_zone_is_read_as_utc() -> None:
    naive = (NOW - timedelta(days=30)).replace(tzinfo=None)
    offers = [_offer("p", None, published_at=naive), _offer("s", None, first_seen_at=naive), _offer("r", 0)]
    assert _order(offers, {"p": 0.85, "s": 0.84, "r": 0.80}) == "rps"
    assert offers[0].published_at == naive   # the offer itself is not rewritten


def test_the_order_does_not_move_during_a_day() -> None:
    late = _offer("l", None, published_at=datetime(2026, 12, 10, 23, 59, tzinfo=UTC))
    early = _offer("e", None, published_at=datetime(2026, 12, 10, 0, 1, tzinfo=UTC))
    assert _order([late, early], {"l": 0.8, "e": 0.8}) == "le"
    assert _order([early, late], {"l": 0.8, "e": 0.8}) == "el"


def test_an_offer_without_a_score_goes_last() -> None:
    assert _order([_offer("n", 0), _offer("s", 0)], {"s": 0.2}) == "sn"


@pytest.mark.parametrize("text", [
    None, "", "scoring: {}\n", "list_order:\n", "list_order: often\n", "list_order: [1]\n", "list_order: {free_days: [\n",
    "list_order: {free_days: soon, full_days: later, max_penalty: high}\n",
    "list_order: {free_days: 30, full_days: 30}\n", "list_order: {free_days: 40}\n",
    "list_order: {free_days: -1}\n", "list_order: {max_penalty: -0.1}\n", "list_order: {max_penalty: 2}\n",
    "list_order: {max_penalty: .nan}\n", "list_order: {free_days: true}\n",
    "list_order: {free_days: 2026-02-30}\n", f"list_order: {{full_days: {'9' * 400}}}\n"])
def test_missing_or_wrong_settings_use_the_defaults(tmp_path: Path, text: str | None) -> None:
    if text is not None:
        (tmp_path / "scoring.yaml").write_text(text, encoding="utf-8")
    assert load_list_order_config(tmp_path) == ListOrderConfig(free_days=3, full_days=30, max_penalty=0.10)


def test_settings_are_read(tmp_path: Path) -> None:
    (tmp_path / "scoring.yaml").write_text(
        "list_order: {free_days: 0, full_days: 10, max_penalty: 0.2}\n", encoding="utf-8")
    assert load_list_order_config(tmp_path) == ListOrderConfig(free_days=0, full_days=10, max_penalty=0.2)


def test_the_shipped_settings_are_the_defaults() -> None:
    import yaml

    shipped = yaml.safe_load(Path("config/scoring.yaml").read_text(encoding="utf-8"))["list_order"]
    assert shipped == {"free_days": 3, "full_days": 30, "max_penalty": 0.10}


# --- the API -----------------------------------------------------------------------------------

@pytest.fixture
def api(isolated_app):  # noqa: ANN001, ANN201
    from fastapi.testclient import TestClient

    cfg = Path(isolated_app.state.config_dir)
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "sources.yaml").write_text("sources:\n  - {name: alpha, type: alpha, active: true}\n", encoding="utf-8")
    client = TestClient(isolated_app)
    client.cfg = cfg
    now = datetime.now(UTC)
    # id: (age in days, score); by score alone: o, r, m, y, z
    offers = {"o": (28, 0.91), "r": (1, 0.85), "m": (20, 0.84), "y": (0, 0.80), "z": (0, 0.55)}
    storage = Storage(db_path=isolated_app.state.db_path)
    storage.init_db()
    storage.upsert_jobs_batch([
        _offer(i, None, published_at=now - timedelta(days=age), countries=["France"])
        for i, (age, _) in offers.items()])
    storage.close()
    runs = RunStorage(db_path=isolated_app.state.db_path)
    runs.init_db()
    runs.create_run("r1")
    runs.store_job_scores("r1", [
        {"job_id": i, "deterministic_score": s, "semantic_score": s, "final_score": s, "score_breakdown": {}}
        for i, (_, s) in offers.items()])
    runs.complete_run("r1", {})
    runs.close()
    client.db = isolated_app.state.db_path
    return client


def _list(api: Any, **params: Any) -> list[dict[str, Any]]:
    response = api.get("/api/jobs", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _ids(api: Any, **params: Any) -> str:
    return "".join(j["id"] for j in _list(api, **params))


def _by_score(api: Any) -> None:
    (api.cfg / "scoring.yaml").write_text("list_order: {max_penalty: 0}\n", encoding="utf-8")


def test_the_list_changes_order_only(api: Any) -> None:
    aged = _list(api)
    counts = [api.get("/api/jobs/count", params=p).json()["count"] for p in ({}, {"min_tier": "strong"})]
    assert "".join(j["id"] for j in aged) == "roymz"
    _by_score(api)
    plain = _list(api)
    assert "".join(j["id"] for j in plain) == "ormyz"
    assert sorted(aged, key=lambda j: j["id"]) == sorted(plain, key=lambda j: j["id"])
    assert counts == [api.get("/api/jobs/count", params=p).json()["count"] for p in ({}, {"min_tier": "strong"})]


def test_the_default_view_is_ordered_by_age_too(api: Any) -> None:
    assert _ids(api, min_tier="relevant") == "roym"   # the page always sends its tier


def test_counting_does_not_read_the_scores(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise AssertionError("a count needs no order, so no score history")

    monkeypatch.setattr(RunStorage, "get_scores_for_list", refuse)
    assert api.get("/api/jobs/count").json() == {"count": 5}
    assert api.get("/api/jobs/countries").json()["total"] == 5


def test_the_tier_is_judged_on_the_score_alone(api: Any) -> None:
    from src.pipeline.scoring import score_to_tier

    assert score_to_tier(84) != score_to_tier(78)   # what "m" would fall to with its penalty
    assert "m" in _ids(api, min_tier=score_to_tier(84))


def test_text_search_and_tracked_offers_keep_their_order(api: Any) -> None:
    storage = Storage(db_path=api.db)
    for jid in "om":
        storage.update_application_status(jid, "to_apply")
    storage.update_application_status("r", "to_apply")
    storage.close()
    search, tracked = _ids(api, q="Offre"), _ids(api, tracked_only=True)
    assert tracked == "orm"
    _by_score(api)
    assert (_ids(api, q="Offre"), _ids(api, tracked_only=True)) == (search, tracked)


def test_pages_follow_one_order(api: Any) -> None:
    pages = [_ids(api, limit=2, offset=o) for o in (0, 2, 4, 6)]
    assert "".join(pages) == _ids(api) == "roymz"
