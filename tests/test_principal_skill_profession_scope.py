"""Technology checks of the requirements gate apply only to IT-preset profiles (#266).

The gate knows one technology word list (programming languages and platforms). It is IT
vocabulary, so it may only reject offers for a profile whose line-of-work preset enables
``requirements.technology_gate`` (the IT preset). For every other profile none of the three
paths that use the list rejects an offer: the title, the description and the AI-claimed
principal technologies (owner decision on #266: "Everywhere").
"""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.discovery.presets import load_presets, technology_gate_applies
from src.evaluation.dataset import load_dataset
from src.evaluation.models import StrategyRef
from src.evaluation.runner import frozen_clock, run_decisions
from src.models.job import Job
from src.pipeline.filter import load_profile
from src.requirements.extractor import RequirementExtractor
from src.requirements.gate import HardConstraintGate
from src.requirements.principal_skill import detect_missing_principal_skills

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"
DATASETS = ROOT / "tests" / "fixtures" / "evaluation" / "datasets"

REPRODUCED_TITLES = [
    "Go-To-Market Manager",
    "Technicien Assembly (H/F)",
    "Chargé de conformité SWIFT",
    "Comptable SAP",
    "Ruby Bar - Serveur",
    "Infirmier(e) - Clinique Java",
]

_ASSEMBLY_DESCRIPTION = (
    "Operateur assembly. Vous travaillerez principalement en assembly de sous-ensembles. "
    "Experience de 5 ans en assembly obligatoire. L'assembly est realisee en equipe. "
    "Poste assembly en 2x8."
)
_RUST_DESCRIPTION = (
    "Vous travaillerez principalement en Rust sur nos outils internes. "
    "Experience de 5 ans en Rust obligatoire. Rust au quotidien, revues de code Rust, "
    "maintenance des services Rust."
)


def _profile(slug: str):
    return load_profile(str(DATASETS / f"g-mo-t-{slug}" / "profile.yaml"))


def _extractor(profile, *, llm=None, skills: list[str] | None = None) -> RequirementExtractor:
    return RequirementExtractor(
        user_skills=list(skills if skills is not None else profile.target_skills),
        llm_provider=llm,
        target_domains=list(profile.target_domains),
        technology_gate=technology_gate_applies(profile, CONFIG),
    )


def _gate() -> HardConstraintGate:
    return HardConstraintGate(user_max_education_level=5)


def _technology_reasons(result) -> list[str]:
    return [
        r.message for r in [*result.reasons, *result.score_penalties]
        if r.type in ("principal_skill", "mandatory_skill", "mandatory_secondary_skill")
    ]


@pytest.mark.parametrize("slug", ["accountant", "sales", "warehouse", "nurse"])
def test_non_it_profiles_are_not_rejected_for_reproduced_titles(slug):
    profile = _profile(slug)
    assert technology_gate_applies(profile, CONFIG) is False
    extractor, gate = _extractor(profile), _gate()
    for title in REPRODUCED_TITLES:
        job = Job(title=title, description="")
        result = gate.check(extractor.extract(job), job)
        assert result.passes, (slug, title, [r.message for r in result.reasons])
        assert not [r for r in result.reasons if r.type == "principal_skill"], (slug, title)


def test_non_it_profile_is_not_rejected_for_a_list_word_in_the_description():
    profile = _profile("warehouse")
    extractor = _extractor(profile, skills=["Soudure", "Montage mecanique"])
    job = Job(title="Operateur de production", description=_ASSEMBLY_DESCRIPTION)
    result = _gate().check(extractor.extract(job), job)
    assert result.passes, [r.message for r in result.reasons]
    assert _technology_reasons(result) == []


def _llm_naming(tech: str) -> MagicMock:
    import json

    llm = MagicMock()
    llm.complete.return_value = json.dumps({
        "education": None,
        "required_skills": [],
        "preferred_skills": [],
        "is_principal_tech_role": True,
        "principal_technologies": [tech],
    })
    return llm


def test_ai_principal_technology_is_only_a_flag_for_non_it_profiles():
    description = (
        "Nous recherchons un comptable pour notre service finance. Vous assurez le "
        "développement des reportings dans SAP et la clôture mensuelle sur SAP."
    )
    gate = _gate()

    def extract(title: str, technology_gate: bool):
        job = Job(title=title, description=description)
        extractor = RequirementExtractor(
            user_skills=["Comptabilité", "Excel"], llm_provider=_llm_naming("SAP"),
            technology_gate=technology_gate,
        )
        return gate.check(extractor.extract(job), job)

    # Non-IT profile: the AI claim is kept as a flag, never a reason.
    for title in ("Comptable SAP", "Comptable"):
        result = extract(title, technology_gate=False)
        assert result.passes, (title, [r.message for r in result.reasons])
        assert any(
            "ai named 'sap' as the job's principal technology" in f.lower() for f in result.flags
        ), result.flags

    # IT profile: today's behaviour — rejected by the title path, and by the AI path alone.
    for title in ("Comptable SAP", "Comptable"):
        result = extract(title, technology_gate=True)
        assert not result.passes, title
        assert any(r.type == "principal_skill" for r in result.reasons), title


def test_it_profiles_keep_all_technology_checks():
    profile = _profile("sysadmin")
    assert technology_gate_applies(profile, CONFIG) is True
    extractor, gate = _extractor(profile), _gate()

    title_job = Job(title="Développeur Rust", description="")
    title_result = gate.check(extractor.extract(title_job), title_job)
    assert not title_result.passes
    assert any(r.type == "principal_skill" and r.requirement == "rust" for r in title_result.reasons)

    desc_job = Job(title="Administrateur outils internes", description=_RUST_DESCRIPTION)
    desc_result = gate.check(extractor.extract(desc_job), desc_job)
    assert not desc_result.passes
    assert any(r.type == "mandatory_skill" and r.requirement == "rust" for r in desc_result.reasons)


def _dataset_job(dataset, base_id: str, *, job_id: str, title: str) -> Job:
    """A copy of a recorded offer (so the filter stage lets it through) under another title."""
    base = next(j for j in dataset.build_jobs() if j.id == base_id)
    return base.model_copy(update={"id": job_id, "title": title})


def test_the_evaluation_runner_uses_the_profile_preset():
    dataset = load_dataset(DATASETS / "g-mo-t-accountant")
    jobs = [
        _dataset_job(dataset, "accountant-01", job_id="scope-1", title="Comptable SAP"),
        _dataset_job(dataset, "accountant-02", job_id="scope-2", title="Comptable général"),
    ]
    with frozen_clock(dt.datetime.fromisoformat(dataset.manifest.as_of)):
        decisions, *_ = run_decisions(dataset, StrategyRef(config_dir=str(CONFIG)), jobs)
    by_id = {d.job_id: d for d in decisions}
    assert by_id["scope-1"].stage != "filter", by_id["scope-1"].reasons
    assert not any("centers on" in r for r in by_id["scope-1"].reasons), by_id["scope-1"].reasons
    assert by_id["scope-1"].verdict == "accept", by_id["scope-1"].reasons


def test_a_bundle_strategy_keeps_it_technology_checks(tmp_path):
    # A strategy bundle holds only filters.yaml and scoring.yaml — no presets folder.
    for name in ("filters.yaml", "scoring.yaml"):
        shutil.copyfile(CONFIG / name, tmp_path / name)
    dataset = load_dataset(DATASETS / "g-mo-t-sysadmin")
    jobs = [_dataset_job(dataset, "sysadmin-02", job_id="scope-rust", title="Ingénieur systèmes Rust")]
    with frozen_clock(dt.datetime.fromisoformat(dataset.manifest.as_of)):
        decisions, _t, _llm, extras = run_decisions(dataset, StrategyRef(config_dir=str(tmp_path)), jobs)
    assert decisions[0].stage != "filter", decisions[0].reasons
    result = extras["gate_results"]["scope-rust"]
    assert any(r.type == "principal_skill" and r.requirement == "rust" for r in result.reasons), result.reasons


def test_preset_flag_is_parsed(tmp_path):
    it = {p.name: p for p in load_presets(CONFIG)}["it"]
    assert it.technology_gate is True

    presets = tmp_path / "presets"
    presets.mkdir()
    (presets / "other.yaml").write_text(
        "name: other\napplies_to_domains:\n- accounting\n", encoding="utf-8",
    )
    (other,) = load_presets(tmp_path)
    assert other.technology_gate is False


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        # No role word in the title: a language word is not the job's principal technology.
        ("Java / Spring Boot", []),
        ("Spring Boot / Angular", []),
        ("Responsable Go-to-Market", []),
        # A role word anywhere in the title: the language counts (framework path included).
        ("Développeur Java", ["java"]),
        ("Développeur Spring Boot", ["java"]),
        ("Ingénieur de développement Java", ["java"]),
        ("Tech Lead Java / React", ["java"]),
    ],
)
def test_a_title_language_counts_only_with_a_role_word(title, expected):
    assert detect_missing_principal_skills(title, ["python", "javascript"]) == expected


def test_prompts_use_mixed_examples(monkeypatch):
    """The AI prompts' examples cover several lines of work, not IT only; field names are kept."""
    from src.ai.config import Phase2Config
    from src.ai.prompt import PROMPT_VERSION, build_job_understanding_prompt, build_prompt_v2
    from src.requirements.extractor import _LLM_EXTRACTION_PROMPT

    for word in ("Excel", "CACES", "Python"):
        assert word in _LLM_EXTRACTION_PROMPT, word

    for build in (build_job_understanding_prompt, build_prompt_v2):
        prompt = build("x")
        for word in ("Excel", "SAP"):
            assert word in prompt, (build.__name__, word)
        for field_name in ("programming_languages", "frameworks", "tools", "technologies"):
            assert f'"{field_name}"' in prompt, (build.__name__, field_name)

    # New examples, new version: AI analyses cached under v1 are not reused.
    assert PROMPT_VERSION == "job_understanding_v2"
    monkeypatch.delenv("PHASE2_PROMPT_VERSION", raising=False)
    assert Phase2Config().prompt_version == PROMPT_VERSION
