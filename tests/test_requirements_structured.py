"""Structured evidence from France Travail fields (v5 L2) and the extractor-agreement report."""

from __future__ import annotations

import pytest

from src.requirements.structured import (
    parse_education_level, parse_experience_years, parse_salary_label, structured_evidence,
)


def _ft(**fields) -> dict:
    return {"_france_travail_raw": {"id": "1", "intitule": "x", **fields}}


@pytest.mark.parametrize("label,years", [
    ("Débutant accepté", 0.0), ("1 An(s)", 1.0), ("5 An(s)", 5.0), ("6 Mois", 0.5),
    ("Expérience exigée", None), ("", None),
])
def test_experience_label(label, years):
    assert parse_experience_years(label) == years


@pytest.mark.parametrize("label,levels", [
    ("Bac+5 et plus ou équivalents", (5, None)), ("Bac+3, Bac+4 ou équivalents", (3, 4)),
    ("Bac+2 ou équivalents", (2, 2)), ("Bac ou équivalent", (0, 0)), ("CAP, BEP et équivalents", (-1, -1)),
    ("Autre", (None, None)),
])
def test_education_label(label, levels):
    assert parse_education_level(label) == levels


def test_salary_label():
    s = parse_salary_label("Annuel de 40000.0 Euros à 50000.0 Euros sur 12.0 mois")
    assert (s.period, s.minimum, s.maximum, s.months, s.currency) == ("annual", 40000.0, 50000.0, 12.0, "EUR")
    h = parse_salary_label("Horaire de 11.88 Euros")
    assert (h.period, h.minimum, h.maximum, h.months) == ("hourly", 11.88, 11.88, None)
    assert parse_salary_label("Selon profil") is None


def test_france_travail_payload_to_typed_evidence():
    ev = structured_evidence("france-travail", _ft(
        romeCode="m1805", romeLibelle="Études et développement informatique", appellationlibelle="Développeur",
        experienceExige="E", experienceLibelle="3 An(s)",
        formations=[{"niveauLibelle": "Bac+5 et plus ou équivalents", "exigence": "E"}, {"niveauLibelle": ""}, "x"],
        salaire={"libelle": "Mensuel de 2500.0 Euros sur 12 mois"}))
    assert (ev.occupation.code, ev.occupation.appellation) == ("M1805", "Développeur")
    assert (ev.experience.required, ev.experience.min_years) == (True, 3.0)
    assert len(ev.education) == 1 and ev.education[0].exigence == "required" and ev.education[0].level_min == 5
    assert (ev.salary.period, ev.salary.minimum) == ("monthly", 2500.0)
    beginner = structured_evidence("france-travail", _ft(experienceExige="D"))
    assert (beginner.experience.required, beginner.experience.min_years) == (False, 0.0)
    empty = structured_evidence("france-travail", _ft(romeCode="bogus"))
    assert empty.occupation is None and empty.experience is None and empty.education == () and empty.salary is None


def test_other_sources_have_no_structured_evidence():
    assert structured_evidence("linkedin", {"romeCode": "M1805"}) is None
    assert structured_evidence("france-travail", None) is None


def test_the_constants_name_the_stored_france_travail_source():
    """P-019: offers are stored under the source NAME of sources.yaml ("france-travail"), not the
    collector type ("france_travail"); with the type, structured evidence and the API/web coverage
    found no offer at all."""
    import yaml

    from src.requirements.structured import FRANCE_TRAVAIL

    sources = yaml.safe_load(open("config/sources.yaml", encoding="utf-8"))["sources"]
    api = next(s for s in sources if s["type"] == "france_travail")
    assert FRANCE_TRAVAIL == api["name"] == "france-travail"
    assert structured_evidence("france-travail", _ft(experienceExige="E", experienceLibelle="3 An(s)")) is not None
