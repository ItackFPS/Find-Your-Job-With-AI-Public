"""Facts shown on an offer card: distance from home, place and remote mode. Invented profile and
temporary databases only."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from src.api import card_facts as module
from src.api.card_facts import card_facts
from src.models.job import Job
from src.models.profile import GeographyPreferences, HomePlace, JobSearchProfile
from src.pipeline.location_distance import distance_config
from src.storage.sqlite import Storage

HOME = {"name": "Lyon", "insee": "69123", "lat": 45.76, "lon": 4.84, "department": "69", "precision": "commune"}
EMPTY = {"distance_km": None, "distance_approximate": False, "place_name": None, "remote_kind": None}
FIELDS = tuple(EMPTY)


def _cfg(**home: Any) -> dict[str, Any]:
    profile = JobSearchProfile(geography=GeographyPreferences(home=HomePlace(**{**HOME, **home}), max_distance_km=50))
    cfg = distance_config(profile)
    assert cfg is not None
    return cfg


def _job(**kwargs: Any) -> Job:
    fields = {"id": "j", "source": "test", "title": "Technicien", "description": "", "countries": ["France"],
              "work_mode": "on_site", "discovered_at": datetime.now(UTC), **kwargs}
    return Job(**fields)


def test_a_commune_gives_an_exact_distance() -> None:
    facts = card_facts(_job(location="Villeurbanne (69)"), _cfg())
    assert isinstance(facts["distance_km"], int) and 0 < facts["distance_km"] < 15
    assert facts["distance_approximate"] is False
    assert facts["place_name"] == "Villeurbanne"


def test_a_departement_is_approximate() -> None:
    facts = card_facts(_job(location=None, department="38"), _cfg())
    assert facts["distance_km"] is not None and facts["distance_approximate"] is True


def test_a_home_known_only_by_departement_is_approximate() -> None:
    facts = card_facts(_job(location="Villeurbanne (69)"), _cfg(insee=None, precision="department"))
    assert facts["distance_approximate"] is True


def test_a_region_has_a_name_but_no_distance() -> None:
    facts = card_facts(_job(location="Bretagne"), _cfg())
    assert facts["distance_km"] is None and facts["place_name"] == "Bretagne"


def test_without_a_home_every_fact_is_empty() -> None:
    assert card_facts(_job(location="Lyon"), None) == EMPTY


def test_an_error_gives_empty_facts(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> None:
        raise ValueError("broken")

    monkeypatch.setattr(module, "assess", broken)
    assert card_facts(_job(location="Lyon"), _cfg()) == EMPTY


@pytest.mark.parametrize(("mode", "remote", "expected"), [
    ("remote", True, "remote"), ("hybrid", False, "hybrid"), ("on_site", False, None)])
def test_remote_kind(mode: str, remote: bool, expected: str | None) -> None:
    facts = card_facts(_job(location="Lyon", work_mode=mode, remote=remote), _cfg())
    assert facts["remote_kind"] == expected


@pytest.mark.parametrize("wording", [
    "Must have the right to work in France.", "You must be eligible to work in the EU."])
def test_an_on_site_offer_with_work_permit_wording_is_not_remote(wording: str) -> None:
    text = f"5 days a week in the office. {wording}"
    assert card_facts(_job(location="Paris (75)", remote=False, description=text), _cfg())["remote_kind"] is None
    hybrid = _job(location="Lyon", remote=False, work_mode="hybrid", description=text)
    assert card_facts(hybrid, _cfg())["remote_kind"] == "hybrid"


@pytest.mark.parametrize(("wording", "expected"), [
    ("Poste sur site, pas de télétravail possible.", None),
    ("Aucun télétravail possible.", None),
    ("Le télétravail partiel n’est pas proposé.", None),
    ("Télétravail partiel non prévu.", None),
    ("Télétravail possible après la période d’essai.", "hybrid"),
    ("2 jours de télétravail par semaine.", "hybrid")])
def test_refused_telework_is_not_shown_as_hybrid(wording: str, expected: str | None) -> None:
    facts = card_facts(_job(location="Villeurbanne (69)", remote=False, description=wording), _cfg())
    assert facts["remote_kind"] == expected


def _client(app: Any, home: dict[str, Any] | None) -> TestClient:
    config = Path(app.state.config_dir)
    config.mkdir(parents=True, exist_ok=True)
    geography = {"preferred_countries": ["France"], "max_distance_km": 50, **({"home": home} if home else {})}
    (config / "profile.yaml").write_text(yaml.safe_dump({"geography": geography}), encoding="utf-8")
    storage = Storage(db_path=app.state.db_path)
    storage.init_db()
    storage.upsert_job(_job(id="near", location="Villeurbanne (69)", sources=["test"]))
    storage.close()
    return TestClient(app)


def test_the_list_and_the_offer_carry_the_same_facts(isolated_app: Any) -> None:
    client = _client(isolated_app, HOME)
    listed = client.get("/api/jobs").json()[0]
    offer = client.get("/api/jobs/near").json()
    assert listed["place_name"] == "Villeurbanne" and listed["distance_km"] is not None
    assert {f: listed[f] for f in FIELDS} == {f: offer[f] for f in FIELDS}


def test_the_list_loads_without_a_home(isolated_app: Any) -> None:
    listed = _client(isolated_app, None).get("/api/jobs").json()[0]
    assert {f: listed[f] for f in FIELDS} == EMPTY
