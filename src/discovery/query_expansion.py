"""Discovery query expansion: derive broad search terms from a user profile.

Converts profile domains/skills into source-specific discovery queries using:
  1. Preset baseline — vocabulary for the profile's line of work, read from
     ``config/presets/*.yaml`` (nothing profession-specific lives in this module)
  2. Profile-aware generation — the profile's own domains, skills and contract terms

The final query set is: baseline + profile_queries, deduplicated and capped at max_queries.

The output is intentionally broad (high recall).
Filtering and ranking are handled downstream.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from src.discovery.adaptive import QueryYieldStats, prioritize_queries
from src.discovery.presets import (
    DiscoveryPreset,
    load_neutral,
    load_domain_keywords,
    load_presets,
    matching_presets,
    normalize_domain,
)

if TYPE_CHECKING:
    from pathlib import Path

    from src.models.profile import JobSearchProfile

logger = logging.getLogger(__name__)

# Maximum discovery queries generated per source.
_DEFAULT_MAX_QUERIES = 12

_MAX_QUERY_LENGTH = 50

@dataclass
class DiscoveryExpansionResult:
    """Provenance metadata for a single source's query expansion."""

    source: str
    language: str
    queries: list[str] = field(default_factory=list)
    baseline_queries: list[str] = field(default_factory=list)
    profile_queries: list[str] = field(default_factory=list)
    rejected_queries: list[str] = field(default_factory=list)
    # Phase LATER / I15: queries that historical yield data promoted ahead of
    # their original static/profile position (a query only appears here if
    # it actually moved earlier — an empty list means either no history was
    # supplied or history simply confirmed the existing order).
    adaptive_promoted: list[str] = field(default_factory=list)


@dataclass
class DiscoveryQuerySet:
    """Broad discovery queries for a specific source (kept for import compatibility)."""

    source: str
    language: str
    queries: list[str] = field(default_factory=list)


class DiscoveryQueryExpander:
    """Generates broad discovery queries from a JobSearchProfile.

    Strategy per expansion call:
      1. Static baseline  — always included, source-specific
      2. Profile queries  — domain/contract/skill terms derived from the profile
    """

    def __init__(
        self,
        max_queries: int = _DEFAULT_MAX_QUERIES,
        config_dir: "str | Path | None" = None,
    ) -> None:
        self._config_dir = config_dir
        self.max_queries = max_queries
        self._last_expansion: dict[str, DiscoveryExpansionResult] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def expand_all(
        self,
        profile: "JobSearchProfile",
        yield_history_by_source: dict[str, dict[str, QueryYieldStats]] | None = None,
    ) -> dict[str, list[str]]:
        """Return discovery queries for all supported source types.

        Returns a dict mapping source_type → list[query_string].
        Expands for france_travail and indeed (FR keywords).

        ``yield_history_by_source``, if given, maps source_type -> the
        per-query yield history for that source (see
        ``src.discovery.adaptive.compute_query_yield_history``) — used to
        reorder (never add/remove) queries by measured historical
        performance. Omitting it (the default) reproduces the exact
        pre-I15 query order.
        """
        yield_history_by_source = yield_history_by_source or {}
        return {
            "france_travail": self.expand(
                profile, source="france_travail", language="fr",
                yield_history=yield_history_by_source.get("france_travail"),
            ),
            "indeed": self.expand(
                profile, source="indeed", language="fr",
                yield_history=yield_history_by_source.get("indeed"),
            ),
        }

    def collector_config(self, profile: "JobSearchProfile", source: str) -> dict[str, Any]:
        """Collector config keys the applicable presets supply for *source*.

        Lists are concatenated (duplicates dropped, order kept), mappings merged.
        The caller applies them only for keys the user's own source config leaves
        empty, so explicit configuration always wins.
        """
        merged: dict[str, Any] = {}
        for preset in self._presets_for(profile):
            for key, value in preset.collector_config.get(source, {}).items():
                if isinstance(value, list):
                    current = merged.setdefault(key, [])
                    current.extend(v for v in value if v not in current)
                elif isinstance(value, dict):
                    merged.setdefault(key, {}).update(value)
                else:
                    merged.setdefault(key, value)
        scope = merged.pop("domain_scope", None)
        if isinstance(scope, dict):
            merged.update(self._scoped_hellowork_config(profile, scope))
        return merged

    def _scoped_hellowork_config(self, profile: "JobSearchProfile", scope: dict[str, Any]) -> dict[str, Any]:
        """``domains`` and ``slug_keywords`` for the profile's domains from a preset's
        ``domain_scope`` (#346): profile domain -> {HelloWork domain: slug keywords}.

        Only the HelloWork domains the profile's domains name are read, each limited to the
        union of their keywords; an empty keyword list keeps that domain's whole taxonomy. No
        profile domain in the scope: {} (the preset's plain ``domains`` stay in force)."""
        wanted = {normalize_domain(d) for d in self._domains(profile)}
        keywords: dict[str, list[str]] = {}
        whole: set[str] = set()
        for domain_key, by_hw_domain in scope.items():
            if normalize_domain(str(domain_key)) not in wanted or not isinstance(by_hw_domain, dict):
                continue
            for hw_domain, kws in by_hw_domain.items():
                hw_domain = str(hw_domain)
                current = keywords.setdefault(hw_domain, [])
                if not kws:
                    whole.add(hw_domain)
                    continue
                current.extend(str(k) for k in kws if str(k) not in current)
        if not keywords:
            return {}
        return {
            "domains": list(keywords),
            "slug_keywords": {d: kws for d, kws in keywords.items() if d not in whole and kws},
        }

    def expand(
        self,
        profile: "JobSearchProfile",
        source: str,
        language: str = "fr",
        yield_history: dict[str, QueryYieldStats] | None = None,
    ) -> list[str]:
        """Generate broad discovery queries for a single source.

        Returns a deduplicated list of query strings: the baseline of every
        preset that applies to the profile, plus the profile's own terms. The
        list is empty when the profile gives nothing to search for (collectors
        then use the queries from their own source configuration).

        LLM queries are ADDITIVE: they extend the baseline, never replace it.

        ``yield_history``, if given (query -> QueryYieldStats for THIS
        source), reorders the static+profile queries by measured historical
        yield before the LLM/cap step — see
        ``src.discovery.adaptive.prioritize_queries`` for the bounded,
        deterministic reordering rules. Never changes which queries are
        included, only their order.
        """
        # 1. Preset baseline (guaranteed floor while a preset applies).
        presets = self._presets_for(profile)
        baseline = _deduplicate_preserve_order(
            [q for p in presets for q in p.baseline.get(source, [])]
        )
        noisy = _noisy_replacements(presets)

        # 2. Profile-derived additions.
        profile_extra = self._profile_queries(profile, source)
        candidates_raw = _deduplicate_preserve_order(baseline + profile_extra)
        ordered, rejected_pre = _apply_quality_filter(candidates_raw, noisy)

        # 2b. Adaptive reordering (Phase LATER / I15) — bounded to a pure
        # permutation of the exact same query list computed above.
        adaptive_promoted: list[str] = []
        if yield_history:
            order_before = ordered
            ordered = prioritize_queries(ordered, yield_history)
            index_before = {q: i for i, q in enumerate(order_before)}
            adaptive_promoted = [
                q for i, q in enumerate(ordered) if index_before[q] > i
            ]


        merged = _deduplicate_preserve_order(ordered)[: self.max_queries]

        # Track profile-only additions (not already in baseline).
        baseline_lower = {b.lower() for b in baseline}
        profile_only = [q for q in profile_extra if q.lower() not in baseline_lower]

        meta = DiscoveryExpansionResult(
            source=source,
            language=language,
            queries=merged,
            baseline_queries=baseline,
            profile_queries=profile_only,
            rejected_queries=rejected_pre,
            adaptive_promoted=[q for q in adaptive_promoted if q in merged],
        )
        self._last_expansion[source] = meta

        logger.info(
            "Discovery expansion: source=%s baseline=%s profile_extra=%s "
            "rejected=%s adaptive_promoted=%s → queries=%s",
            source,
            baseline,
            profile_only,
            meta.rejected_queries,
            meta.adaptive_promoted,
            merged,
        )

        return merged

    # ------------------------------------------------------------------
    # Profile-aware query generation
    # ------------------------------------------------------------------

    def _presets_for(self, profile: "JobSearchProfile") -> list[DiscoveryPreset]:
        return matching_presets(load_presets(self._config_dir), self._domains(profile))

    def _domains(self, profile: "JobSearchProfile") -> list[str]:
        """The profile's domains plus the vocabulary keys typed labels resolve to."""
        from src.pipeline.domain_vocabulary import effective_domains  # src.pipeline imports discovery

        return effective_domains(profile, load_domain_keywords(self._config_dir))

    def _profile_queries(
        self,
        profile: "JobSearchProfile",
        source: str,
    ) -> list[str]:
        """Derive extra queries from the profile (domains + contracts + skills).

        Order: the profile's own domains first (so the cap never drops them in
        favour of preset extras), then preset extras per selected domain and
        contract, then skills.
        """
        extra: list[str] = []
        presets = self._presets_for(profile)
        # Domains no preset owns (free text, an ESCO occupation label…): the user's
        # own words are the query.
        custom = [
            d.strip().replace("_", " ")
            for d in profile.target_domains
            if d.strip() and not any(p.owns(d) for p in presets)
        ]
        # Occupations the user picked (French label first: these are French sources).
        custom.extend(_occupation_terms(profile))

        if source in ("france_travail", "apec", "indeed"):
            fr_terms = load_neutral(self._config_dir).contract_terms.get("fr", {})
            extra.extend(custom)
            for contract in profile.contract_types:
                term = fr_terms.get(contract)
                if term:
                    extra.extend(f"{term} {domain}" for domain in custom)
            for preset in presets:
                by_domain = preset.domain_queries.get(source, {})
                for domain in self._domains(profile):
                    extra.extend(by_domain.get(normalize_domain(domain), []))
                for contract in profile.contract_types:
                    extra.extend(preset.contract_queries.get(source, {}).get(contract, []))

            if source == "france_travail":
                # Skills work as-is on France Travail.
                for skill in profile.target_skills:
                    skill = skill.strip()
                    if skill and 2 <= len(skill) <= 25:
                        extra.append(skill)

        return extra

    # ------------------------------------------------------------------
    # Partition vocabulary
    # ------------------------------------------------------------------

    def generate_partition_vocabulary(
        self,
        profile: "JobSearchProfile",
        source: str,
    ) -> list[str]:
        """Return a profile-prioritised list of partition terms for *source*.

        Used by the France Travail collector to build compound queries when a
        broad query is saturated. With a matching preset, its profile-relevant
        terms come first, then the rest of its vocabulary; without one, the
        profession-neutral vocabulary from ``config/discovery.yaml``.

        Returns [] for unsupported sources.
        """
        if source != "france_travail":
            return []

        presets = self._presets_for(profile)
        if not presets:
            return _deduplicate_preserve_order(
                load_neutral(self._config_dir).partition_vocabulary.get(source, [])
            )

        result: list[str] = []
        seen: set[str] = set()

        def add(term: str) -> None:
            if term not in seen:
                seen.add(term)
                result.append(term)

        # Profile-relevant terms first (affinity order per domain)
        for preset in presets:
            for domain in profile.target_domains:
                for term in preset.partition_affinity.get(normalize_domain(domain), []):
                    add(term)
        for preset in presets:
            for term in preset.partition_vocabulary:
                add(term)

        return result


# ---------------------------------------------------------------------------
# Module-level helpers (public — imported by tests and callers)
# ---------------------------------------------------------------------------

def apply_preset_collector_config(
    cfg: dict[str, Any],
    profile: "JobSearchProfile",
    source: str,
    config_dir: "str | Path | None" = None,
) -> dict[str, Any]:
    """``cfg`` plus the collector config the profile's line-of-work presets supply for
    *source*, only for keys ``cfg`` leaves empty: explicit configuration always wins."""
    merged = dict(cfg)
    expander = DiscoveryQueryExpander(config_dir=config_dir)
    preset = expander.collector_config(profile, source)
    if cfg.get("domains"):
        # HelloWork's per-category keywords narrow the preset's domains only: domains
        # configured explicitly are read whole (#346).
        preset.pop("slug_keywords", None)
    for key, value in preset.items():
        if not merged.get(key):
            merged[key] = value
    return merged


def _occupation_terms(profile: "JobSearchProfile") -> list[str]:
    """Search words for the profile's target occupations (French label, else keyword)."""
    terms: list[str] = []
    for entry in profile.target_occupations:
        term = (entry.label_fr or entry.keyword or entry.label).strip()
        if "(" in term:
            term = term[: term.index("(")].strip()
        if term:
            terms.append(term)
    return terms


def _noisy_replacements(presets: list[DiscoveryPreset]) -> dict[str, str | None]:
    """Merged noisy-query rules of the presets that apply."""
    merged: dict[str, str | None] = {}
    for preset in presets:
        merged.update(preset.noisy_replacements)
    return merged


def _apply_quality_filter(
    queries: list[str],
    noisy_replacements: dict[str, str | None] | None = None,
) -> tuple[list[str], list[str]]:
    """Apply quality rules to a list of queries.

    Returns (accepted, rejected).  Handles noisy term replacement/rejection
    (``noisy_replacements``: lowercase query -> safer query, ``None`` rejects)
    and length limits.  Does NOT deduplicate — call _deduplicate_preserve_order
    before or after as needed.
    """
    noisy = noisy_replacements or {}
    accepted: list[str] = []
    rejected: list[str] = []

    for q in queries:
        q = q.strip()
        if not q:
            continue
        if len(q) > _MAX_QUERY_LENGTH:
            rejected.append(q)
            continue
        q_lower = q.lower()
        if q_lower in noisy:
            replacement = noisy[q_lower]
            if replacement is None:
                rejected.append(q)
            else:
                accepted.append(replacement)
        else:
            accepted.append(q)

    return accepted, rejected


def _deduplicate_preserve_order(queries: list[str]) -> list[str]:
    """Remove duplicate queries (case-insensitive) while preserving insertion order."""
    seen: set[str] = set()
    result: list[str] = []
    for q in queries:
        key = q.lower().strip()
        if key and key not in seen:
            seen.add(key)
            result.append(q)
    return result
