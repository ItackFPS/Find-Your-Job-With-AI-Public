"""The orchestrator hands each collector what the profile's line of work supplies.

A discovery preset (config/presets/) supplies collector config keys (``queries``,
``categories``, ``occupations`` …) only for keys the source's own config leaves empty;
a profile outside every preset gets none of it, only its own discovery queries.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.collectors.base import BaseCollector, CollectorResult

_SEEN: dict[str, dict[str, Any]] = {}


class _Recorder(BaseCollector):
    def __init__(self, config: dict | None = None) -> None:
        self._config = dict(config or {})

    def collect(self) -> CollectorResult:
        _SEEN["config"] = self._config
        return CollectorResult(source_name="indeed", jobs=[])


def _run(tmp_path: Path, monkeypatch, profile_yaml: str, source_config: str = "") -> dict[str, Any]:
    from src.collectors.registry import registry
    from src.pipeline.orchestrator import run_pipeline

    _SEEN.clear()
    monkeypatch.setenv("INDEED_API_KEY", "x")      # the legacy key counts as choosing Indeed
    monkeypatch.setattr(registry, "get_collector_class", lambda src_type: _Recorder)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "profile.yaml").write_text(profile_yaml, encoding="utf-8")
    (config_dir / "filters.yaml").write_text("{}\n", encoding="utf-8")
    (config_dir / "sources.yaml").write_text(
        "sources:\n  - {name: indeed, type: indeed, active: true" + source_config + "}\n",
        encoding="utf-8",
    )
    result = run_pipeline(db_path=str(tmp_path / "t.db"), config_dir=str(config_dir))
    assert result.status == "completed", result.error
    return _SEEN["config"]


def test_it_profile_gets_the_preset_queries(tmp_path, monkeypatch) -> None:
    config = _run(tmp_path, monkeypatch, "target_domains: [software_development]\n")
    assert {"keyword": "devops engineer", "location": "France"} in config["queries"]


def test_the_source_config_wins_over_the_preset(tmp_path, monkeypatch) -> None:
    config = _run(
        tmp_path, monkeypatch, "target_domains: [software_development]\n",
        ", config: {queries: [{keyword: mine, location: Lyon}]}",
    )
    assert config["queries"] == [{"keyword": "mine", "location": "Lyon"}]


def test_a_nurse_gets_her_own_queries_and_no_it_config(tmp_path, monkeypatch) -> None:
    config = _run(tmp_path, monkeypatch, "target_domains: [infirmier]\n")
    assert "queries" not in config
    assert config["discovery_queries"] == ["infirmier"]


def test_target_occupations_are_searched(tmp_path, monkeypatch) -> None:
    config = _run(
        tmp_path, monkeypatch,
        "target_occupations:\n  - {label: electrician, keyword: electrician, label_fr: électricien}\n",
    )
    assert config["discovery_queries"] == ["électricien"]


@pytest.mark.parametrize("profile", ["target_domains: []\n", "{}\n"])
def test_an_empty_profile_searches_nothing_by_default(tmp_path, monkeypatch, profile) -> None:
    config = _run(tmp_path, monkeypatch, profile)
    assert "queries" not in config
    assert not config.get("discovery_queries")


def _run_indeed(tmp_path: Path, monkeypatch, profile_yaml: str) -> dict[str, Any]:
    from src.collectors.registry import registry
    from src.pipeline.orchestrator import run_pipeline

    _SEEN.clear()
    monkeypatch.setattr(registry, "get_collector_class", lambda src_type: _Recorder)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "profile.yaml").write_text(profile_yaml, encoding="utf-8")
    (config_dir / "filters.yaml").write_text("{}\n", encoding="utf-8")
    (config_dir / "sources.yaml").write_text(
        "sources:\n  - {name: indeed, type: indeed, active: true}\n", encoding="utf-8")
    result = run_pipeline(db_path=str(tmp_path / "t.db"), config_dir=str(config_dir))
    assert result.status == "completed", result.error
    return _SEEN["config"]


def test_indeed_gets_the_profile_home_as_its_local_partition(tmp_path, monkeypatch) -> None:
    """#305: the local partition of a nationwide Indeed search is the home and its radius."""
    config = _run_indeed(tmp_path, monkeypatch, (
        "target_domains: [infirmier]\n"
        "geography:\n"
        "  home: {name: Clermont-Ferrand, insee: '63113', lat: 45.7797, lon: 3.0863, department: '63'}\n"
        "  max_distance_km: 60\n"))
    assert config["local_area"] == {"name": "Clermont-Ferrand", "radius_km": 60, "strict": True}  # strict by default


@pytest.mark.parametrize("precision, strict", [("commune", True), ("department", False)])
def test_a_strict_distance_reaches_the_indeed_local_area(tmp_path, monkeypatch, precision, strict) -> None:
    """A home known only as a département has a wider margin: the nationwide search stays."""
    config = _run_indeed(tmp_path, monkeypatch, (
        "target_domains: [infirmier]\n"
        "geography:\n"
        "  home: {name: Clermont-Ferrand, insee: '63113', lat: 45.7797, lon: 3.0863, department: '63',"
        f" precision: {precision}}}\n"
        "  max_distance_km: 60\n"
        "  strict_distance: true\n"))
    assert config["local_area"].get("strict", False) is strict


def test_the_collect_stage_names_the_sources_still_running(tmp_path, monkeypatch) -> None:
    """One slow source left the bar at "2 / 3" for minutes with nothing said (2026-12-23)."""
    from src.collectors.registry import registry
    from src.pipeline.orchestrator import run_pipeline

    monkeypatch.setattr(registry, "get_collector_class", lambda src_type: _Recorder)
    (tmp_path / "profile.yaml").write_text("target_domains: [infirmier]\n", encoding="utf-8")
    (tmp_path / "filters.yaml").write_text("{}\n", encoding="utf-8")
    (tmp_path / "sources.yaml").write_text(
        "sources:\n  - {name: indeed, type: indeed, active: true}\n"
        "  - {name: france-travail-web, type: france_travail_web, active: true}\n", encoding="utf-8")
    seen: list[dict[str, Any]] = []
    run_pipeline(db_path=str(tmp_path / "t.db"), config_dir=str(tmp_path),
                 progress_callback=lambda stage, s: seen.append(dict(s["stage_progress"])))
    collect = [p for p in seen if p.get("stage") == "collect"]
    assert collect[0] == {"stage": "collect", "processed": 0, "total": 2,
                          "waiting": ["france-travail-web", "indeed"]}
    assert collect[-1]["processed"] == 2 and collect[-1]["waiting"] == []


def test_indeed_without_a_home_gets_no_local_area(tmp_path, monkeypatch) -> None:
    config = _run_indeed(tmp_path, monkeypatch, "target_domains: [infirmier]\n")
    assert "local_area" not in config


def test_france_travail_gets_the_search_area_departments(tmp_path, monkeypatch) -> None:
    """#310: saturated France Travail queries are read per département of the search area."""
    from src.collectors.registry import registry
    from src.pipeline.orchestrator import run_pipeline

    monkeypatch.setenv("FRANCE_TRAVAIL_CLIENT_ID", "id")
    monkeypatch.setenv("FRANCE_TRAVAIL_CLIENT_SECRET", "secret")
    monkeypatch.setattr("src.collectors.france_travail.FranceTravailCollector._get_or_refresh_token",
                        lambda self, client: "tok")
    _SEEN.clear()
    monkeypatch.setattr(registry, "get_collector_class", lambda src_type: _Recorder)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "profile.yaml").write_text(
        "target_domains: [infirmier]\n"
        "geography:\n"
        "  home: {name: Clermont-Ferrand, insee: '63113', lat: 45.7797, lon: 3.0863, department: '63'}\n"
        "  max_distance_km: 50\n", encoding="utf-8")
    (config_dir / "filters.yaml").write_text("{}\n", encoding="utf-8")
    (config_dir / "sources.yaml").write_text(
        "sources:\n  - {name: france-travail, type: france_travail, active: true}\n", encoding="utf-8")
    result = run_pipeline(db_path=str(tmp_path / "t.db"), config_dir=str(config_dir))
    assert result.status == "completed", result.error
    assert "63" in _SEEN["config"]["departments"]
