"""Staged HelloWork offers get description tags from the profile's technology list (issue #338).

The HelloWork scanner normalizes offers without a profile and the staging table keeps no skills,
so the offers reach the pipeline with ``skills == []``. The run tags them where they enter the
pipeline, like ``normalize_job`` does for the other sources: with the profile's technology list,
nothing when the profile has none (never the app's IT list), and structured skills are kept.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from src.models.job import Job
from src.pipeline.normalize import description_skills, tag_missing_skills
from src.requirements.principal_skill import extract_known_technologies

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "tests" / "fixtures" / "evaluation" / "datasets" / "synthetic-ai-filter-50"

TEXT = "Développeur Python — stack Django, PostgreSQL et Docker"


def _job(job_id: str, skills: list[str] | None = None) -> Job:
    return Job(id=job_id, source="hellowork", title="Développeur Python",
               description="Stack Django, PostgreSQL et Docker.", skills=skills or [],
               discovered_at=datetime.now(UTC))


# -- helper -------------------------------------------------------------------------------------

def test_tag_missing_skills_fills_only_empty_skills():
    empty, structured = _job("a"), _job("b", ["COBOL"])
    tag_missing_skills([empty, structured], vocabulary := _profile_vocabulary())
    assert empty.skills and empty.skills == description_skills(empty.title, empty.description or "", vocabulary)
    assert structured.skills == ["COBOL"]


def test_tag_missing_skills_without_a_vocabulary_tags_nothing():
    # None must not fall back to the app's IT list (extract_known_technologies(text, None) does).
    assert extract_known_technologies(TEXT, None)
    job = _job("a")
    tag_missing_skills([job], None)
    assert job.skills == []


def test_description_skills_none_tags_nothing():
    assert description_skills("Développeur Python", TEXT, None) == []


# -- end to end: the real run_pipeline with a staged snapshot -----------------------------------

def _profile_vocabulary():
    from src.discovery.presets import technology_vocabulary
    from src.pipeline.filter import load_profile
    from tests.fixtures.profiles import TEST_PROFILE_PATH

    vocabulary = technology_vocabulary(load_profile(TEST_PROFILE_PATH), ROOT / "config")
    assert vocabulary is not None, "the test profile is expected to have a technology list"
    return vocabulary


def _config(tmp_path: Path) -> Path:
    from tests.fixtures.profiles import TEST_PROFILE_PATH

    cfg = tmp_path / "config"
    cfg.mkdir()
    shutil.copy(TEST_PROFILE_PATH, cfg / "profile.yaml")
    for name in ("filters.yaml", "scoring.yaml", "semantic_config.yaml", "personalization.yaml"):
        shutil.copy(ROOT / "config" / name, cfg / name)
    (cfg / "decisions.yaml").write_text("enabled: false\n", encoding="utf-8")
    return cfg


def _run_and_read_skills(tmp_path: Path, jobs: list[Job]) -> dict[str, list[str]]:
    from src.pipeline.orchestrator import run_pipeline
    from tests.test_decision_journal_orchestrator import _FakeEmbeddingService

    db = tmp_path / "jobs.db"
    with patch("src.embeddings.embedding.EmbeddingService", _FakeEmbeddingService):
        result = run_pipeline(db_path=str(db), config_dir=str(_config(tmp_path)),
                              prefetched_hellowork_jobs=jobs)
    assert result.status == "completed", result.error
    with sqlite3.connect(db) as conn:
        return {i: json.loads(s) for i, s in conn.execute("SELECT id, skills FROM jobs")}


def _staged_jobs() -> tuple[list[Job], dict[str, list[str]]]:
    """The dataset's offers as staged: every other offer with structured skills loses them,
    as a staging row does (staging keeps no skills); the others keep theirs."""
    from src.evaluation.dataset import load_dataset

    jobs = load_dataset(DS).build_jobs()
    structured = [j for j in jobs if j.skills]
    for job in structured[::2]:
        job.skills = []
    return jobs, {j.id: list(j.skills) for j in jobs}


def test_staged_offers_get_the_profile_technologies_and_keep_structured_skills(tmp_path):
    vocabulary = _profile_vocabulary()
    jobs, before = _staged_jobs()
    expected_tags = {j.id: description_skills(j.title, j.description or "", vocabulary)
                     for j in jobs if not j.skills}

    stored = _run_and_read_skills(tmp_path, jobs)

    tagged = {i: s for i, s in stored.items() if expected_tags.get(i)}
    assert tagged, "no staged offer naming a technology was stored"
    for job_id, skills in tagged.items():
        assert skills == expected_tags[job_id]
    kept = {i: s for i, s in stored.items() if before.get(i)}
    assert kept, "no staged offer with structured skills was stored"
    for job_id, skills in kept.items():
        assert skills == before[job_id]


def test_staged_offers_get_no_tags_when_the_profile_has_no_technology_list(tmp_path):
    jobs, before = _staged_jobs()
    untagged = {i for i, s in before.items() if not s}

    with patch("src.discovery.presets.technology_vocabulary", return_value=None):
        stored = _run_and_read_skills(tmp_path, jobs)

    assert untagged & stored.keys()
    for job_id in untagged & stored.keys():
        assert stored[job_id] == []
