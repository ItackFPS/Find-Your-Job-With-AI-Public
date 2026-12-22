"""Career-stage check (src/requirements/career_level.py, F5.2) and its gate/filter wiring."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.models.profile import JobSearchProfile
from src.pipeline.filter import build_filter_config, load_filters
from src.requirements.career_level import (
    allowed_max_rank,
    assess_career_level,
    career_config,
    job_level_signals,
    title_vocabulary,
    years_to_rank,
)
from src.requirements.experience import extract_experience
from src.requirements.gate import HardConstraintGate, gate_jobs
from src.requirements.models import ConstraintState, ExperienceRequirement, Importance, JobRequirements

ENGINE = load_filters("config/filters.yaml")
VOCAB = title_vocabulary(ENGINE["seniority_exclusions"])
JUNIOR = allowed_max_rank(["graduate", "junior"], stretch=False)


def _job(title: str, description: str = "", employment_type: str | None = None, jid: str = "j1"):
    return SimpleNamespace(id=jid, title=title, description=description, employment_type=employment_type)


def _assess(title, description="", employment_type=None, years=None, importance=Importance.MANDATORY,
            max_rank=JUNIOR):
    exp = ExperienceRequirement(min_years=years, importance=importance) if years is not None else None
    return assess_career_level(job_level_signals(title, description, employment_type, exp, VOCAB), max_rank)


def _profile(levels, stretch=False, **extra):
    return JobSearchProfile(profile_version=2, targets={"levels": levels, "stretch": stretch}, **extra)


@pytest.mark.parametrize("years,level", [(0, 1), (1, 2), (2, 2), (3, 3), (4, 3), (5, 4), (7, 4), (8, 5), (15, 5)])
def test_years_map_to_career_ranks(years, level):
    assert years_to_rank(years) == level


def test_stretch_allows_one_level_up():
    assert allowed_max_rank(["junior"], False) == 2 and allowed_max_rank(["junior"], True) == 3
    assert allowed_max_rank([], True) is None


def test_fitting_offer_is_satisfied():
    a = _assess("Développeur Python Junior", years=1)
    assert a.state == ConstraintState.SATISFIED and not a.conflicts


def test_people_management_with_a_senior_title_rejects():
    a = _assess("Senior Engineering Manager", "Vous encadrerez une équipe de 6 développeurs.")
    assert a.state == ConstraintState.VIOLATED
    assert {s.kind for s in a.conflicts} == {"title", "responsibilities"}


def test_people_management_with_fitting_years_goes_to_review():
    a = _assess("Lead developer", "You will manage a team of 3.", years=2)
    assert a.state == ConstraintState.UNKNOWN


def test_lower_level_offer_is_not_a_conflict():
    a = _assess("Stagiaire data", employment_type="Stage", max_rank=allowed_max_rank(["senior"], False))
    assert a.state == ConstraintState.SATISFIED


def test_no_target_is_not_a_conflict():
    assert _assess("Senior Engineer", max_rank=None).state == ConstraintState.SATISFIED


# Owner decision 2026-12-22: a title that states a level above the targets rejects by itself.
@pytest.mark.parametrize("title", [
    "Senior Data Engineer", "Développeur Sénior Python", "Ingénieur DevOps confirmé",
    "Ingénieur Système Windows Expérimenté - H/F", "Lead Developer React", "Tech Lead Backend",
    "Team Leader support informatique (F/H)", "Leader Technique Cybersécurité", "Head of Data",
    "Responsable informatique", "Responsable adjoint du support", "Manager Adjoint(e) Cybersécurité",
    "Chef de projet digital", "Chef/fe de Projet - Cybersécurité", "Chef(fe) de projet technique",
    "Cheffe de projet SI", "Responsables de la Sécurité Opérationnelle", "Directeur·rice informatique",
    "Principal Software Engineer", "Staff Engineer Platform",
    "Directeur technique", "CTO startup",
])
def test_a_title_above_the_targets_rejects(title):
    a = _assess(title, "Rejoignez une équipe produit.")
    assert a.state == ConstraintState.VIOLATED, (title, a.message)


# A doubt keeps the offer, for review.
@pytest.mark.parametrize("title,years", [
    ("Senior Engineer", 2),                                        # the stated years fit
    ("Lead dev", 1),
    ("Data Scientist Senior", 0),
    ("IA & SI - Consultant-e Junior - CTO Advisory", None),        # the title names a fitting level too
    ("Technicien confirmé/Admin junior (H/F)", None),
    ("Assistant(e) chef(fe) de projet", None),
    ("Assistant / Assistante chef de projet informatique (H/F)", None),   # helps the role
    ("Assistant(e) Responsable Informatique (H/F)", None),
    ("Adjoint(e) au responsable technique (H/F)", None),
    ("Ingénieur Support Systèmes - Expertise Linux - Leader IT Innovant", None),   # the company
])
def test_a_doubtful_title_conflict_goes_to_review(title, years):
    a = _assess(title, years=years)
    assert a.state == ConstraintState.UNKNOWN, (title, a.message)
    assert any(s.kind == "title" for s in a.conflicts)


def test_gate_rejects_a_senior_title_and_flags_a_doubtful_one():
    cfg = career_config(_profile(["graduate", "junior"]), ENGINE["seniority_exclusions"])
    gate = HardConstraintGate(user_max_education_level=None, career_level=cfg)
    jobs = [_job("Senior Python Developer", jid="a"),
            _job("Assistant chef de projet informatique", jid="b"),
            _job("Développeur junior", jid="c")]
    passing, results = gate_jobs(jobs, {j.id: JobRequirements() for j in jobs}, gate)
    assert [j.id for j in passing] == ["b", "c"]
    assert results["a"].reasons[0].type == "career_level" and not results["a"].passes
    assert results["b"].pass_with_uncertainty and results["b"].states["seniority"] == ConstraintState.UNKNOWN
    assert any(f.startswith("Career level:") for f in results["b"].flags)
    assert results["c"].states["seniority"] == ConstraintState.SATISFIED and not results["c"].uncertainty


def test_gate_uses_the_extracted_years():
    cfg = career_config(_profile(["junior"]), ENGINE["seniority_exclusions"])
    gate = HardConstraintGate(user_max_education_level=None, career_level=cfg)
    job = _job("Senior Engineer", "Vous managerez une équipe. 2 ans d'expérience minimum requis.")
    req = JobRequirements(experience=extract_experience(job.description))
    result = gate.check(req, job)
    assert result.passes and result.uncertainty            # the years fit: review, not reject


def test_v1_profile_keeps_the_keyword_rejection_and_no_career_check():
    v1 = JobSearchProfile(experience={"excluded_seniority": ["senior"]})
    cfg = build_filter_config(v1, ENGINE)
    assert cfg["career_level"] is None and "senior" in cfg["seniority"]["exclude"]
    gate = HardConstraintGate(user_max_education_level=None, career_level=cfg["career_level"])
    assert "seniority" not in gate.check(JobRequirements(), _job("Senior dev")).states


def test_v2_profile_with_targets_turns_the_title_keyword_rejection_off():
    v2 = _profile(["junior"], experience={"excluded_seniority": ["senior", "lead"]})
    cfg = build_filter_config(v2, ENGINE)
    assert cfg["seniority"]["exclude"] == [] and cfg["career_level"]["max_rank"] == 2
    # v2 without target levels: every level is shown, no keyword rejection and no career check
    empty = build_filter_config(_profile([], experience={"excluded_seniority": ["senior"]}), ENGINE)
    assert empty["seniority"]["exclude"] == [] and empty["career_level"]["max_rank"] is None
    gate = HardConstraintGate(user_max_education_level=None, career_level=empty["career_level"])
    result = gate.check(JobRequirements(), _job("Senior dev"))
    assert "seniority" not in result.states and not result.uncertainty


def test_scoring_prefers_the_target_levels_of_a_v2_profile():
    from src.pipeline.scoring import build_scoring_config

    v1 = JobSearchProfile(experience={"preferred_levels": ["junior", "entry_level", "graduate"]})
    v2 = _profile(["graduate", "junior"], experience={"preferred_levels": ["senior"]})
    kw = lambda p: set(build_scoring_config({}, p, ENGINE)["scoring"]["seniority_match"]["preferred_level_keywords"])  # noqa: E731
    assert kw(v2) == kw(v1) == {"junior", "debutant", "entry level", "graduate"}


def test_stretch_level_is_preferred_by_scoring_too():
    from src.pipeline.scoring import build_scoring_config

    kws = build_scoring_config({}, _profile(["mid"], stretch=True), ENGINE)["scoring"]["seniority_match"][
        "preferred_level_keywords"]
    assert "senior" in kws and "mid" in kws
    assert _assess("Senior Python Developer", max_rank=allowed_max_rank(["mid"], True)).state == \
        ConstraintState.SATISFIED


def test_typographic_apostrophe_still_detects_people_management():
    a = _assess("Engineering Manager Senior", "Management d\u2019équipe de 6 personnes.")
    assert a.state == ConstraintState.VIOLATED


def test_confirme_is_mid_level():
    assert VOCAB["confirme"] == 3
    assert _assess("Développeur Python confirmé", years=3,
                   max_rank=allowed_max_rank(["mid"], False)).state == ConstraintState.SATISFIED


def test_compound_words_are_not_level_signals():
    assert not job_level_signals("Multi-stage Build Engineer", "", None, None, VOCAB)


def test_rejection_carries_the_career_rule_version():
    from src.requirements.career_level import CAREER_RULE_VERSION

    cfg = career_config(_profile(["junior"]), ENGINE["seniority_exclusions"])
    gate = HardConstraintGate(user_max_education_level=None, career_level=cfg)
    rejected = gate.check(JobRequirements(), _job("Senior Manager", "You will manage a team of 5."))
    assert rejected.reasons[0].rule_version == CAREER_RULE_VERSION

def test_profile_targets_are_whole_groups_and_never_stretch():
    # Four choices on the Profile page (owner decision 2026-12-08): Stage, Alternance,
    # Junior (graduate + junior) and Senior (mid to manager); no "one level above" any more.
    targets = _profile(["junior"], stretch=True).targets
    assert targets.levels == ["graduate", "junior"] and targets.stretch is False
    assert _profile(["internship", "lead"]).targets.levels == ["internship", "mid", "senior", "lead", "manager"]
    assert _profile([]).targets.levels == []
