"""Description skill tags follow the profile's technology list (follow-up of the skill-tag audit).

A pipeline run tags offers without structured skills with the technologies their text mentions,
using the profile's technology list: none for a profile whose preset has no list (healthcare),
the IT list for a software profile. Temporary databases and a fake collector; no network."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
import pytest

from src.collectors.base import BaseCollector, CollectorResult

_OFFER = {"source_job_id": "n1", "url": "https://example.test/n1", "title": "Infirmier developer",
          "company": "Clinique Test", "location": "Paris",
          "description": "Infirmier et developer : saisie des soins dans SAP chaque jour."}


class _Source(BaseCollector):
    def __init__(self, config: dict | None = None) -> None:
        super().__init__(rate_limit_delay=0)

    def collect(self) -> CollectorResult:
        return CollectorResult(source_name="src", jobs=[dict(_OFFER)], errors=[])


def _run(tmp_path: Path, monkeypatch, profile: str | None) -> list[str]:  # noqa: ANN001
    from src.api.runner import PipelineRunner
    from src.collectors import freeze
    from src.collectors.registry import registry
    from src.storage.runs import RunStorage

    monkeypatch.setattr(registry, "get_collector_class", lambda _type: _Source)
    monkeypatch.setattr(freeze, "ENFORCED", False)  # only the fake collector above runs
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    if profile is not None:
        (config_dir / "profile.yaml").write_text(profile, encoding="utf-8")
    (config_dir / "filters.yaml").write_text(
        "domain_keywords:\n  healthcare:\n    title: [infirmier]\n"
        "  software_development:\n    title: [developer]\n", encoding="utf-8")
    (config_dir / "sources.yaml").write_text("sources:\n  - {name: src, type: src, active: true}\n",
                                              encoding="utf-8")
    db = str(tmp_path / "jobs.db")
    rs = RunStorage(db_path=db)
    rs.init_db()
    rs.create_run("run-0")
    rs.close()
    PipelineRunner(db_path=db, config_dir=str(config_dir))._execute("run-0")
    conn = sqlite3.connect(db)
    try:
        stored = [json.loads(r[0]) for r in conn.execute("SELECT skills FROM jobs")]
    finally:
        conn.close()
    assert len(stored) == 1, "the fake collector's offer was not stored"
    return stored[0]


@pytest.mark.parametrize(("profile", "expected"), [
    ("target_domains: [healthcare]\ntarget_skills: [soins]\n", []),
    (None, []),                                                     # no profile: no tags
    ("target_domains: [software_development]\ntarget_skills: [python]\n", ["sap"]),
])
def test_description_tags_follow_the_profile_technology_list(tmp_path, monkeypatch, profile, expected) -> None:  # noqa: ANN001
    assert _run(tmp_path, monkeypatch, profile) == expected
