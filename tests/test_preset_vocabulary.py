"""Line-of-work vocabulary lives in config/presets, not in code.

Scoring's mid-tier role hints and the Stats page groupings come from the preset that
applies to the profile: an IT profile keeps them, any other profile gets neutral ones.
"""

from __future__ import annotations

import ast
import logging
import re
import shutil
from pathlib import Path

import pytest

from src.discovery.presets import (
    app_technology_vocabulary,
    load_presets,
    technology_gate_applies,
    technology_vocabulary,
)
from src.models.job import Job
from src.models.profile import JobSearchProfile
from src.pipeline.filter import load_filters
from src.pipeline.scoring import _score_domain_relevance, build_scoring_config, load_scoring_config
from src.requirements.principal_skill import detect_missing_principal_skills, extract_known_technologies
from src.requirements.vocabulary import parse_technologies
from src.storage.runs import RunStorage
from src.storage.sqlite import Storage

CONFIG = Path(__file__).parent.parent / "config"
FILTERS = load_filters(str(CONFIG / "filters.yaml"))
IT = next(p for p in load_presets() if p.name == "it")


def _scoring_cfg(profile: JobSearchProfile) -> dict:
    return build_scoring_config(
        load_scoring_config(str(CONFIG / "scoring.yaml")), profile, FILTERS, esco_synonyms={}
    )


def test_the_it_preset_carries_the_vocabulary_that_left_the_code() -> None:
    assert "ingenieur" in IT.broad_title_indicators and "devops" in IT.broad_title_indicators
    assert IT.technologies_only is True
    assert "docker" in IT.tool_keywords
    assert "Cybersecurity" in {name for name, _ in IT.title_categories}


@pytest.mark.parametrize("title,expected_it,expected_nurse", [
    ("Ingénieur calcul", 0.35, 0.45),
    ("Technicien de maintenance", 0.35, 0.45),
    ("Boulanger", 0.45, 0.45),
])
def test_mid_tier_role_hint_applies_only_to_an_it_profile(title, expected_it, expected_nurse) -> None:
    it_cfg = _scoring_cfg(JobSearchProfile(target_domains=["devops"]))
    nurse_cfg = _scoring_cfg(JobSearchProfile(target_domains=["infirmier"]))
    assert _score_domain_relevance(title, None, it_cfg) == expected_it
    assert _score_domain_relevance(title, None, nurse_cfg) == expected_nurse


def test_a_profile_without_domains_gets_no_role_hint() -> None:
    cfg = _scoring_cfg(JobSearchProfile())
    assert cfg["scoring"]["domain_relevance"]["broad_title_indicators"] == []


@pytest.fixture
def stats_storages(tmp_path: Path):
    db = str(tmp_path / "t.db")
    s = Storage(db_path=db)
    s.init_db()
    for job in (
        Job(id="n1", title="Infirmier DE", source="test", skills=["soins infirmiers", "python"]),
        Job(id="n2", title="Aide-soignant", source="test", skills=[
            "soins infirmiers", "Configurer le poste de travail aux besoins de l'utilisateur"]),
    ):
        s.upsert_job(job)
    rs = RunStorage(db_path=db)
    rs.init_db()
    rs.create_run("run-1")
    rs.complete_run("run-1", {})
    rs.store_job_scores("run-1", [{"job_id": "n1", "final_score": 0.9}, {"job_id": "n2", "final_score": 0.8}])
    yield s, rs
    s.close()
    rs.close()


def test_stats_for_a_non_it_profile_keep_its_skills_and_drop_sentence_noise(stats_storages) -> None:
    from src.api.routes.jobs import compute_job_stats

    s, rs = stats_storages
    stats = compute_job_stats(s, rs, JobSearchProfile(target_domains=["infirmier"]))
    names = {f.name: f.count for f in stats.skills}
    assert names == {"soins infirmiers": 2, "python": 1}
    assert stats.tools == []
    assert stats.title_categories == []


def test_stats_for_an_it_profile_keep_the_technology_filter(stats_storages) -> None:
    from src.api.routes.jobs import compute_job_stats

    s, rs = stats_storages
    stats = compute_job_stats(s, rs, JobSearchProfile(target_domains=["devops"]))
    assert {f.name for f in stats.skills} == {"python"}


def test_stats_without_a_profile_are_neutral(stats_storages) -> None:
    from src.api.routes.jobs import compute_job_stats

    s, rs = stats_storages
    stats = compute_job_stats(s, rs)
    assert "soins infirmiers" in {f.name for f in stats.skills}
    assert stats.title_categories == []


def test_apply_preset_collector_config_never_overrides_the_sources_own_keys() -> None:
    from src.discovery.query_expansion import apply_preset_collector_config

    profile = JobSearchProfile(target_domains=["devops"])
    assert apply_preset_collector_config({"domains": ["sante"]}, profile, "hellowork") == {
        "domains": ["sante"]}
    # A devops profile reads only the devops categories of HelloWork's IT domain (#346).
    assert apply_preset_collector_config({}, profile, "hellowork") == {
        "domains": ["informatique"],
        "slug_keywords": {"informatique": ["devops", "release", "cloud"]}}
    assert apply_preset_collector_config({}, JobSearchProfile(target_domains=["infirmier"]),
                                         "hellowork") == {}


# ---------------------------------------------------------------------------
# Technology word list of the requirements gate (#266 AC2/AC3)
# ---------------------------------------------------------------------------

SRC_REQUIREMENTS = Path(__file__).parent.parent / "src" / "requirements"

# Top-level names whose strings are not scanned, with the reason:
# - extractor._LLM_EXTRACTION_PROMPT: AI prompt examples, mixed across lines of work by owner
#   decision on #266;
# - extractor._TECHNICAL_CONTEXT_CUES and llm_corroboration._GENERIC_NON_TECH_TOKENS: stay in code
#   for now (owner answer on the #266 follow-up: "Main list only"), proposed as a follow-up issue.
_AC3_EXCLUDED = {
    ("extractor.py", "_LLM_EXTRACTION_PROMPT"),
    ("extractor.py", "_TECHNICAL_CONTEXT_CUES"),
    ("llm_corroboration.py", "_GENERIC_NON_TECH_TOKENS"),
}


def _technology_tokens() -> set[str]:
    """Languages, variants, families, platforms and frameworks of the IT preset (3+ characters).
    Role words and aliases are not scanned: words such as 'lead' or 'ingenieur' are legitimately
    used by other gate rules (career level, education)."""
    v = IT.technologies
    assert v is not None
    tokens: set[str] = set(v.platforms) | {fw for fw, _ in v.framework_languages}
    for canonical, variants in (*v.languages, *v.families):
        tokens.add(canonical)
        tokens.update(variants)
    return {t for t in tokens if len(t) >= 3}


def _docstring_ids(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def _top_level_name(node: ast.stmt) -> str | None:
    if isinstance(node, ast.Assign) and node.targets and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    return None


def test_the_it_preset_carries_the_technology_word_list() -> None:
    v = IT.technologies
    assert v is not None
    languages = dict(v.languages)
    assert "rust" in languages and "golang" in languages["go"]
    assert "django" in dict(v.families)["python"]
    assert "developpeur" in v.title_role_words
    assert "r" in v.role_adjacent_names
    assert ".net" in {name for name, _ in v.attached_suffix}


def test_the_it_preset_gates_ambiguous_free_text_words() -> None:
    v = IT.technologies
    assert v is not None
    gated = dict(v.free_text_context)
    for token in ("spring", "express", "rails", "play", "helm", "shell", "rest", "spark"):
        assert gated.get(token), token
    noise = {"echo", "fiber", "gin", "tokio", "next", "ts", "assembly", "groovy", "electron", "jakarta"}
    assert noise <= v.free_text_excluded


def test_src_requirements_holds_no_technology_word_list() -> None:
    tokens = _technology_tokens()
    assert tokens, "the IT preset carries no technology word list"
    patterns = {t: re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])") for t in tokens}
    hits: list[str] = []
    for path in sorted(SRC_REQUIREMENTS.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = _docstring_ids(tree)
        for top in tree.body:
            name = _top_level_name(top)
            if (path.name, name) in _AC3_EXCLUDED:
                continue
            for node in ast.walk(top):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                    text = node.value.lower()
                    for token in sorted(t for t, p in patterns.items() if p.search(text)):
                        hits.append(f"{path.name}:{node.lineno} [{name}] {token!r}")
    assert not hits, (
        "Technology words in src/requirements — move them to the preset "
        "(config/presets/it.yaml, requirements.technologies), or add the top-level name to "
        "_AC3_EXCLUDED with a reason:\n" + "\n".join(hits)
    )


def _preset_dir(tmp_path: Path, presets: dict[str, str]) -> Path:
    shutil.copyfile(CONFIG / "filters.yaml", tmp_path / "filters.yaml")
    (tmp_path / "presets").mkdir()
    for name, text in presets.items():
        (tmp_path / "presets" / f"{name}.yaml").write_text(text, encoding="utf-8")
    return tmp_path


_DEVOPS = JobSearchProfile(target_domains=["devops"])


def test_gate_preset_without_word_list_uses_the_apps_list(tmp_path: Path, caplog) -> None:
    cfg = _preset_dir(tmp_path, {"custom": (
        "applies_to_domains: [devops]\nrequirements:\n  technology_gate: true\n")})
    with caplog.at_level(logging.WARNING, logger="src.discovery.presets"):
        vocab = technology_vocabulary(_DEVOPS, cfg)
    assert vocab is not None
    assert vocab.known_technologies == app_technology_vocabulary().known_technologies
    assert "has no usable requirements.technologies.languages" in caplog.text


def test_a_preset_word_list_replaces_the_apps_list(tmp_path: Path) -> None:
    cfg = _preset_dir(tmp_path, {"custom": (
        "applies_to_domains: [devops]\nrequirements:\n  technology_gate: true\n"
        "  technologies:\n    languages: {zig: [zig]}\n    title_role_words: [developer]\n")})
    vocab = technology_vocabulary(_DEVOPS, cfg)
    assert vocab is not None
    assert detect_missing_principal_skills("Zig Developer", ["python"], vocab) == ["zig"]
    assert detect_missing_principal_skills("Rust Developer", ["python"], vocab) == []


def test_two_gate_presets_merge_their_lists(tmp_path: Path) -> None:
    preset = ("applies_to_domains: [devops]\nrequirements:\n  technology_gate: true\n"
              "  technologies:\n    languages: {{{lang}: [{lang}]}}\n    title_role_words: [developer]\n")
    cfg = _preset_dir(tmp_path, {"a": preset.format(lang="zig"), "b": preset.format(lang="nim")})
    vocab = technology_vocabulary(_DEVOPS, cfg)
    assert vocab is not None
    assert [name for name, _ in vocab.languages] == ["zig", "nim"]
    assert detect_missing_principal_skills("Zig / Nim Developer", [], vocab) == ["zig", "nim"]


def test_two_gate_presets_merge_their_free_text_context(tmp_path: Path) -> None:
    preset = ("applies_to_domains: [devops]\nrequirements:\n  technology_gate: true\n"
              "  technologies:\n    languages: {{java: [java]}}\n    platforms: [shell]\n"
              "    free_text_context: {{shell: [{qualifier}]}}\n")
    cfg = _preset_dir(tmp_path, {"a": preset.format(qualifier="bash"), "b": preset.format(qualifier="unix")})
    vocab = technology_vocabulary(_DEVOPS, cfg)
    assert vocab is not None
    assert extract_known_technologies("Station Shell", vocab) == []
    assert extract_known_technologies("Shell et bash", vocab) == ["shell"]
    assert extract_known_technologies("Shell Unix", vocab) == ["shell"]


def test_non_gate_profile_gets_no_vocabulary() -> None:
    nurse = JobSearchProfile(target_domains=["infirmier"])
    assert technology_vocabulary(nurse, CONFIG) is None
    assert technology_gate_applies(nurse, CONFIG) is False
    # Content, not identity: the preset cache key is the config path as given.
    vocab = technology_vocabulary(_DEVOPS, CONFIG)
    assert vocab is not None and IT.technologies is not None
    assert vocab.known_technologies == IT.technologies.known_technologies
    assert vocab.languages == IT.technologies.languages


def test_vocabulary_without_r_or_dotnet_rules_does_not_crash() -> None:
    vocab = parse_technologies({"languages": {"java": ["java"]}, "title_role_words": ["developer"]})
    assert vocab is not None
    assert detect_missing_principal_skills("Développeur.net R developer", [], vocab) == []
    assert detect_missing_principal_skills("Java developer", [], vocab) == ["java"]


def test_empty_role_word_lists_match_nothing() -> None:
    no_roles = parse_technologies({"languages": {"java": ["java"]}})
    assert no_roles is not None and no_roles.role_pattern is None
    assert detect_missing_principal_skills("Responsable logistique java", [], no_roles) == []
    glued = parse_technologies({"languages": {".net": [".net"]},
                                "attached_suffix_languages": {".net": {"role_words": []}}})
    assert glued is not None
    assert detect_missing_principal_skills("commercial planet.net", [], glued) == []
    short = parse_technologies({"languages": {"r": ["r"]},
                                "role_adjacent_languages": {"r": {"role_words": [], "slash_partners": []}}})
    assert short is not None
    assert detect_missing_principal_skills("Analyste r confirme", [], short) == []
