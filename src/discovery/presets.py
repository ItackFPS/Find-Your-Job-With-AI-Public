"""Line-of-work vocabulary loaded from configuration, not from code.

Two kinds of files under ``config/``:

* ``discovery.yaml`` — profession-neutral vocabulary used for every profile.
* ``presets/*.yaml`` — vocabulary for one line of work (``it.yaml`` ships with the
  project): discovery queries, scoring hints and Stats page groupings. A preset
  applies to a profile when the profile's ``target_domains`` contains one of the
  preset's ``applies_to_domains``. Used by discovery (``src/discovery``), scoring
  (``src/pipeline/scoring.py``), the Stats API (``src/api/routes/jobs.py``) and the
  requirements gate (``technology_vocabulary``: the technology word list of
  ``requirements.technologies``, for profiles a preset with ``requirements.technology_gate``
  applies to).

A missing or malformed file never raises: discovery degrades to the profile's own
terms and the problem is logged (collectors must not crash the pipeline).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    from src.requirements.vocabulary import TechnologyVocabulary

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


def normalize_domain(value: str) -> str:
    """Case- and whitespace-insensitive key for comparing domain names."""
    return " ".join(value.casefold().split())


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if isinstance(v, (str, int)) and str(v).strip()]


def _list_map(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        return {}
    return {str(k): _str_list(v) for k, v in value.items()}


def _nested_list_map(value: Any) -> dict[str, dict[str, list[str]]]:
    if not isinstance(value, dict):
        return {}
    return {str(k): _list_map(v) for k, v in value.items()}


@dataclass(frozen=True)
class DiscoveryPreset:
    """Search vocabulary for one line of work."""

    name: str
    domains: frozenset[str]
    baseline: dict[str, list[str]] = field(default_factory=dict)
    domain_queries: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    contract_queries: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    partition_vocabulary: list[str] = field(default_factory=list)
    partition_affinity: dict[str, list[str]] = field(default_factory=dict)
    noisy_replacements: dict[str, str | None] = field(default_factory=dict)
    # Per source type: collector config keys (``queries``, ``categories``,
    # ``occupations`` …) the preset supplies when the user's own source config
    # leaves them out.
    collector_config: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Scoring: title words that make an unmatched title a mid-tier role guess.
    broad_title_indicators: tuple[str, ...] = ()
    # Stats page: title buckets (name, keywords), tools listed apart from skills, and
    # whether skills are limited to known technology names.
    title_categories: tuple[tuple[str, tuple[str, ...]], ...] = ()
    tool_keywords: frozenset[str] = frozenset()
    technologies_only: bool = False
    # Requirements gate: the technology word list of ``src/requirements`` (title,
    # description and AI-claimed principal technologies) may reject offers only for
    # profiles a preset with this flag applies to.
    technology_gate: bool = False
    # Requirements gate: the technology word list (``requirements.technologies``); None when the
    # preset has no usable list (a gate preset then uses the app's list, see technology_vocabulary).
    technologies: "TechnologyVocabulary | None" = None

    def owns(self, domain: str) -> bool:
        return normalize_domain(domain) in self.domains


@dataclass(frozen=True)
class NeutralDiscovery:
    """Profession-neutral vocabulary from ``config/discovery.yaml``."""

    contract_terms: dict[str, dict[str, str]] = field(default_factory=dict)
    partition_vocabulary: dict[str, list[str]] = field(default_factory=dict)


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        logger.warning("Discovery config %s unreadable (%s) — ignoring it", path, exc)
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _collector_config(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict):
        return {}
    return {str(k): dict(v) for k, v in value.items() if isinstance(v, dict)}


def _title_categories(value: Any) -> tuple[tuple[str, tuple[str, ...]], ...]:
    if not isinstance(value, list):
        return ()
    out: list[tuple[str, tuple[str, ...]]] = []
    for item in value:
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            out.append((str(item["name"]).strip(), tuple(_str_list(item.get("keywords")))))
    return tuple(out)


def _parse_preset(path: Path, raw: dict[str, Any]) -> DiscoveryPreset | None:
    domains = frozenset(normalize_domain(d) for d in _str_list(raw.get("applies_to_domains")))
    if not domains:
        logger.warning("Discovery preset %s has no applies_to_domains — ignoring it", path)
        return None
    d = raw.get("discovery") if isinstance(raw.get("discovery"), dict) else {}
    scoring = raw.get("scoring") if isinstance(raw.get("scoring"), dict) else {}
    stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
    from src.requirements.vocabulary import parse_technologies  # lazy: keeps discovery imports light

    requirements = raw.get("requirements")
    technology_gate = isinstance(requirements, dict) and requirements.get("technology_gate") is True
    technologies = parse_technologies(requirements.get("technologies")) if isinstance(requirements, dict) else None
    noisy_raw = d.get("noisy_replacements")
    noisy: dict[str, str | None] = {}
    if isinstance(noisy_raw, dict):
        for k, v in noisy_raw.items():
            noisy[str(k).casefold()] = None if v is None else str(v)
    return DiscoveryPreset(
        name=str(raw.get("name") or path.stem),
        domains=domains,
        baseline=_list_map(d.get("baseline")),
        domain_queries=_nested_list_map(d.get("domain_queries")),
        contract_queries=_nested_list_map(d.get("contract_queries")),
        partition_vocabulary=_str_list(d.get("partition_vocabulary")),
        partition_affinity=_list_map(d.get("partition_affinity")),
        noisy_replacements=noisy,
        collector_config=_collector_config(d.get("collector_config")),
        broad_title_indicators=tuple(_str_list(scoring.get("broad_title_indicators"))),
        title_categories=_title_categories(stats.get("title_categories")),
        tool_keywords=frozenset(k.casefold() for k in _str_list(stats.get("tool_keywords"))),
        technologies_only=bool(stats.get("technologies_only", False)),
        technology_gate=technology_gate,
        technologies=technologies,
    )


@lru_cache(maxsize=8)
def _load_presets_cached(config_dir: str) -> tuple[DiscoveryPreset, ...]:
    presets_dir = Path(config_dir) / "presets"
    if not presets_dir.is_dir():
        logger.warning("No discovery presets folder at %s", presets_dir)
        return ()
    presets = []
    for path in sorted(presets_dir.glob("*.yaml")):
        preset = _parse_preset(path, _read_yaml(path))
        if preset is not None:
            presets.append(preset)
    return tuple(presets)


@lru_cache(maxsize=8)
def _load_neutral_cached(config_dir: str) -> NeutralDiscovery:
    raw = _read_yaml(Path(config_dir) / "discovery.yaml")
    terms: dict[str, dict[str, str]] = {}
    if isinstance(raw.get("contract_terms"), dict):
        for lang, table in raw["contract_terms"].items():
            if isinstance(table, dict):
                terms[str(lang)] = {
                    str(k): str(v).strip() for k, v in table.items() if str(v).strip()
                }
    return NeutralDiscovery(
        contract_terms=terms,
        partition_vocabulary=_list_map(raw.get("partition_vocabulary")),
    )


def load_presets(config_dir: str | Path | None = None) -> tuple[DiscoveryPreset, ...]:
    """Every preset found in ``<config_dir>/presets`` (cached per directory)."""
    return _load_presets_cached(str(config_dir or DEFAULT_CONFIG_DIR))


def load_neutral(config_dir: str | Path | None = None) -> NeutralDiscovery:
    """The profession-neutral vocabulary (cached per directory)."""
    return _load_neutral_cached(str(config_dir or DEFAULT_CONFIG_DIR))


@lru_cache(maxsize=8)
def _load_domain_keywords_cached(config_dir: str) -> dict[str, Any]:
    keywords = _read_yaml(Path(config_dir) / "filters.yaml").get("domain_keywords")
    return keywords if isinstance(keywords, dict) else {}


def load_domain_keywords(config_dir: str | Path | None = None) -> dict[str, Any]:
    """The ``domain_keywords`` vocabulary of ``filters.yaml`` ({} when unreadable)."""
    return _load_domain_keywords_cached(str(config_dir or DEFAULT_CONFIG_DIR))


def matching_presets(
    presets: tuple[DiscoveryPreset, ...], target_domains: list[str]
) -> list[DiscoveryPreset]:
    """Presets that apply to a profile with these ``target_domains``."""
    return [p for p in presets if any(p.owns(d) for d in target_domains)]


@lru_cache(maxsize=1)
def app_technology_vocabulary() -> "TechnologyVocabulary":
    """The app's own technology word list: every list of the shipped presets
    (``DEFAULT_CONFIG_DIR/presets``), merged. Used where no profile is known (normalization's
    skill tags, the Stats and Skills pages), for the AI "known" check of profiles without
    technology checks, and as the fallback of a gate preset that carries no list."""
    from src.requirements.vocabulary import EMPTY_VOCABULARY, merge

    vocabs = [p.technologies for p in load_presets(DEFAULT_CONFIG_DIR) if p.technologies is not None]
    if not vocabs:
        logger.warning("No preset in %s carries requirements.technologies — no technology word list",
                       DEFAULT_CONFIG_DIR / "presets")
        return EMPTY_VOCABULARY
    return merge(vocabs)


def technology_vocabulary(profile: Any, config_dir: str | Path | None = None) -> "TechnologyVocabulary | None":
    """The technology word list for the profile's requirements gate, or None when no preset that
    enables ``requirements.technology_gate`` applies to it (no technology checks).

    The profile's domains are resolved with the ``domain_keywords`` of
    ``<config_dir>/filters.yaml``. Presets come from ``<config_dir>/presets`` when that folder
    exists, else from the app's own ``config/``: a strategy bundle folder (evaluation, lab
    replays) holds only ``filters.yaml`` and ``scoring.yaml``, and presets are not part of a
    strategy. A gate preset without a usable list uses the app's list (logged).
    """
    from src.pipeline.domain_vocabulary import effective_domains  # src.pipeline imports discovery
    from src.requirements.vocabulary import merge

    root = Path(config_dir or DEFAULT_CONFIG_DIR)
    presets_root = root if (root / "presets").is_dir() else DEFAULT_CONFIG_DIR
    domains = effective_domains(profile, load_domain_keywords(root))
    gate_presets = [p for p in matching_presets(load_presets(presets_root), domains) if p.technology_gate]
    if not gate_presets:
        return None
    vocabs = []
    for preset in gate_presets:
        if preset.technologies is None:
            logger.warning(
                "Preset %s enables requirements.technology_gate but has no usable "
                "requirements.technologies.languages — using the app's list", preset.name,
            )
            vocabs.append(app_technology_vocabulary())
        else:
            vocabs.append(preset.technologies)
    return merge(vocabs)


def technology_gate_applies(profile: Any, config_dir: str | Path | None = None) -> bool:
    """True when a preset that enables ``requirements.technology_gate`` applies to the profile
    (see ``technology_vocabulary``)."""
    return technology_vocabulary(profile, config_dir) is not None
