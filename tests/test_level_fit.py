"""The level factor (ADR 0041): the title, the years asked, then the words offers use.

The wording only ranks: no gate reads it.
"""

from __future__ import annotations

from typing import Any

import pytest

from src.models.job import Job
from src.pipeline.level_wording import wording_level
from src.pipeline.scoring import (
    _apply_weights,
    _compute_factors,
    _score_level_fit,
    _scoring_weights,
    build_scoring_config,
    explain_score,
    load_scoring_config,
    score_job,
)
from src.requirements.models import GateResult
from tests.fixtures.profiles import TEST_PROFILE_PATH


@pytest.mark.parametrize("text,expected", [
    ("Débutant accepté", "entry"), ("Jeune diplômé bienvenu", "entry"), ("Première expérience", "entry"),
    ("Aucune expérience exigée", "entry"),
    ("Expérience significative", "experienced"), ("Solide expérience", "experienced"),
    ("Profil confirmé", "experienced"),
    ("Débutant non accepté", None), ("Débutants s'abstenir", None), ("Pas de débutant", None),
    ("Junior-entreprise", None), ("Aucune expérience significative exigée", None),
    ("Débutant accepté, expérience significative appréciée", None), ("", None)])
def test_wording(text: str, expected: str | None) -> None:
    assert wording_level("Technicien", text) == expected


@pytest.mark.parametrize("text,expected", [
    ("DÉBUTANTS ACCEPTÉS", "entry"), ("Débutant(e) accepté(e)", "entry"), ("Jeune diplômé·e", "entry"),
    ("Débutant(e) non accepté(e)", None), ("Débutant·e·s non accepté·e·s", None), ("Débutants s’abstenir", None),
    ("Débutant(e)s non accepté(e)s", None), ("Débutant(e)s s'abstenir", None), ("Débutant(e)s accepté(e)s", "entry"),
    ("Débutant\n   non   accepté", None), ("Première\nexpérience", "entry"),
    ("Expérience professionnelle\nsignificative", "experienced"), ("Profil expérimenté(e)", "experienced"),
    ("Vous rejoignez une équipe sérieuse", None)])
def test_wording_reads_the_usual_spellings(text: str, expected: str | None) -> None:
    assert wording_level("Technicien", text) == expected


def test_the_title_counts_as_wording_and_nothing_is_none() -> None:
    assert wording_level("Technicien, débutant accepté", None) == "entry"
    assert wording_level(None, None) is None


# --- the factor ----------------------------------------------------------------------------------

def _config(*, use_wording: bool = True, preferred: tuple[str, ...] = ("junior", "debutant")) -> dict[str, Any]:
    return {"scoring": {
        "seniority_match": {"preferred_level_keywords": list(preferred)}, "level_fit": {"use_wording": use_wording}}}


def _job(title: str = "Technicien réseau", description: str = "", **extra: Any) -> Job:
    return Job(id="j", source="test", source_job_id="j", title=title, description=description,
               canonical_url="https://example.test/j", content_hash="h", **extra)


def _years(years: int | None) -> GateResult:
    return GateResult(passes=True, min_experience_years=years)


def _level(job: Job, years: int | None = None, **config: Any) -> float:
    return _score_level_fit(job, _config(**config), _years(years))


def test_known_years_win_over_wording() -> None:
    offer = _job(description="Débutant accepté")
    assert _level(offer, 3) == pytest.approx(0.70)
    assert _level(offer, 1) == 1.0
    assert _level(_job("Technicien junior"), 3) == pytest.approx(0.70)


def test_wording_scores() -> None:
    assert _level(_job(description="Débutant accepté")) == 0.9
    assert _level(_job(description="Expérience significative")) == 0.3
    assert _level(_job(description="Rejoignez-nous")) == 0.5
    assert _level(_job(description="Débutant accepté, expérience significative appréciée")) == 0.5


def test_a_title_at_a_target_level_scores_1() -> None:
    assert _level(_job("Technicien junior", "Expérience significative")) == 1.0


def test_a_title_above_the_targets_scores_0() -> None:
    offer = _job("Ingénieur réseau senior", "Débutant accepté")
    assert _level(offer) == 0.0
    assert _level(offer, 1) == 0.0
    explained = explain_score(offer, _config(), _years(1))
    assert explained.seniority_gate_fired
    assert explained.composite == pytest.approx(explained.pre_gate_score * 0.55)


def test_only_a_title_fires_the_seniority_gate() -> None:
    """A setting of 0 is a low score, not a title above the targets."""
    old = {"scoring": {"seniority_match": {"weight": 0.15}, "experience_fit": {"weight": 0.10, "floor": 0, "unknown_score": 0}}}
    wording = _config()
    wording["scoring"]["level_fit"]["experienced_score"] = 0
    for offer, config, years in ((_job(), old, 9), (_job(), old, None),
                                 (_job(description="Expérience significative"), wording, None)):
        explained = explain_score(offer, config, _years(years))
        assert explained.factors["level_fit"] == pytest.approx(0.0, abs=1e-5)
        assert not explained.seniority_gate_fired


def test_a_level_given_by_the_source_counts_when_the_title_says_nothing() -> None:
    assert _level(_job(raw_payload={"job_level": "Senior"})) == 0.0
    assert _level(_job(raw_payload={"job_level": "Junior"})) == 1.0


def test_wording_is_ignored_when_told_so() -> None:
    assert _level(_job(description="Débutant accepté"), use_wording=False) == 0.5
    assert _score_level_fit(_job(description="Débutant accepté"), {"scoring": {}}, None) == 0.5


def test_the_factor_replaces_the_two_old_ones() -> None:
    factors = _compute_factors(_job(), _config())
    assert list(factors) == ["location_fit", "domain_relevance", "skills_match", "level_fit"]


# --- the settings --------------------------------------------------------------------------------

def _profile(levels: list[str], *, version: int = 2, stretch: bool = False) -> Any:
    from src.pipeline.filter import load_profile

    profile = load_profile(TEST_PROFILE_PATH)
    if version == 1:
        profile.profile_version = 1
        profile.experience.preferred_levels = levels
        return profile
    profile.profile_version = 2
    # model_construct: "stretch" is always off for a saved profile, an old one may still hold it.
    profile.targets = type(profile.targets).model_construct(levels=levels, stretch=stretch)
    return profile


def _built(profile: Any, scoring: dict[str, Any] | None = None) -> dict[str, Any]:
    return build_scoring_config({"scoring": scoring or {}}, profile, {}, esco_synonyms={})


@pytest.mark.parametrize("levels,version,stretch,expected", [
    (["internship"], 2, False, True), (["alternance"], 2, False, True), (["graduate", "junior"], 2, False, True),
    (["graduate", "junior"], 2, True, True),   # the stretch level does not count
    (["graduate", "junior", "mid", "senior"], 2, False, False), (["mid", "senior", "lead", "manager"], 2, False, False),
    ([], 2, False, False),
    (["entry_level", "junior"], 1, False, True), (["junior", "senior"], 1, False, False), ([], 1, False, False)])
def test_wording_is_ignored_for_a_senior_target(levels: list[str], version: int, stretch: bool, expected: bool) -> None:
    config = _built(_profile(levels, version=version, stretch=stretch))
    assert config["scoring"]["level_fit"]["use_wording"] is expected
    assert _score_level_fit(_job(description="Débutant accepté"), config, None) == (0.9 if expected else 0.5)


def test_the_shipped_weights_and_their_defaults_agree() -> None:
    expected = {"location_fit": 0.35, "domain_relevance": 0.25, "skills_match": 0.25, "level_fit": 0.15}
    shipped = load_scoring_config("config/scoring.yaml")
    assert _scoring_weights(shipped) == expected == _scoring_weights({})
    level = shipped["scoring"]["level_fit"]
    assert (level["entry_score"], level["experienced_score"], level["unknown_score"]) == (0.9, 0.3, 0.5)
    assert shipped["scoring"]["gates"]["top_location_bonus"] == 0.10
    assert not {"seniority_match", "experience_fit"} & set(shipped["scoring"])


def test_an_edited_older_configuration_keeps_its_level_share() -> None:
    old = {"scoring": {
        "location_fit": {"weight": 0.30}, "domain_relevance": {"weight": 0.25}, "skills_match": {"weight": 0.20},
        "seniority_match": {"weight": 0.15, "junior_bonus": 1.2},
        "experience_fit": {"weight": 0.10, "decay_per_year": 0.2, "floor": 0.1, "unknown_score": 0.6}}}
    assert _scoring_weights(old) == {
        "location_fit": 0.30, "domain_relevance": 0.25, "skills_match": 0.20, "level_fit": pytest.approx(0.25)}
    assert _score_level_fit(_job(), old, _years(3)) == pytest.approx(0.6)
    assert _score_level_fit(_job(), old, _years(9)) == pytest.approx(0.1)
    assert _score_level_fit(_job(), old, None) == 0.6
    old["scoring"]["seniority_match"]["weight"] = 0.05   # an edited share is kept too
    assert _scoring_weights(old)["level_fit"] == pytest.approx(0.15)
    old["scoring"]["level_fit"] = {"weight": 0.4, "decay_per_year": 0.1}   # the new section wins
    assert _scoring_weights(old)["level_fit"] == 0.4
    assert _score_level_fit(_job(), old, _years(3)) == pytest.approx(0.8)


def test_wording_moves_the_score_in_the_right_direction() -> None:
    config = _built(_profile(["graduate", "junior"]), load_scoring_config("config/scoring.yaml")["scoring"])
    entry, neutral, experienced = (
        score_job(_job(description=d), config) for d in ("Débutant accepté", "Bonjour", "Expérience significative"))
    assert entry - neutral == pytest.approx(0.15 * 0.4)
    assert neutral - experienced == pytest.approx(0.15 * 0.2)


def test_wording_never_rejects() -> None:
    from src.requirements.extractor import RequirementExtractor
    from src.requirements.gate import HardConstraintGate, gate_jobs

    texts = ("Débutant accepté", "Expérience significative", "Débutants s'abstenir", "Profil confirmé", "Bonjour")
    offers = [_job(description=t).model_copy(update={"id": str(i)}) for i, t in enumerate(texts)]
    extractor = RequirementExtractor(user_skills=[])
    gate = HardConstraintGate(
        user_max_education_level=5, user_max_years_experience=2,
        career_level={"max_rank": 2, "levels": ["graduate", "junior"], "vocabulary": {}})
    passed, _ = gate_jobs(offers, {o.id: extractor.extract(o) for o in offers}, gate)
    assert [o.id for o in passed] == [o.id for o in offers]


# --- the top of the scale ------------------------------------------------------------------------

def _composite(value: float, *, bonus: float = 0.10, full: float = 0.10, **factors: float) -> float:
    names = ("location_fit", "domain_relevance", "skills_match", "level_fit")
    return _apply_weights({name: value for name in names} | factors,
                          {"scoring": {"gates": {"top_location_bonus": full}}}, location_bonus=bonus)


def test_the_best_nearby_offers_do_not_tie() -> None:
    """Weights plus bonus reach 1.10; cutting at 1.0 gave every offer above it the same score."""
    scores = [_composite(v) for v in (0.85, 0.90, 0.92, 0.95, 0.98, 1.0)]
    assert scores == sorted(set(scores))
    assert scores[-1] == pytest.approx(1.0) and scores[-2] < 1.0


def test_only_scores_above_090_are_compressed() -> None:
    assert _composite(0.80) == pytest.approx(0.90)
    assert _composite(0.70) == pytest.approx(0.80)
    assert _composite(1.0, bonus=0.0) == pytest.approx(0.95)   # an offer elsewhere follows the same scale


def test_without_a_bonus_the_scale_is_unchanged() -> None:
    for full in (0.0, -0.10):   # a negative setting must not divide by zero
        assert _composite(0.97, bonus=0.0, full=full) == pytest.approx(0.97)


def test_the_gates_apply_before_the_compression() -> None:
    assert _composite(1.0, level_fit=0.0) == pytest.approx((0.85 + 0.10) * 0.55)
    assert _composite(1.0, domain_relevance=0.05) == pytest.approx(0.40)
