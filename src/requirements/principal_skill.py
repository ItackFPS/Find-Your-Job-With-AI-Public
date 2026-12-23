"""Principal skill detection from job titles.

Detects when a job title is centered on a technology the candidate does not know.

A "principal skill" is one that defines the core competency of the role —
e.g. the language or framework whose name appears in the job title as the
primary identifier (not just a passing mention in the description).

Decision: a technology is treated as principal when it appears in the job
title AND is not in the candidate's profile (or covered by a known language-
family relationship).  The title is the strongest available signal.

Examples:
    "Développeur Rust"        → Rust is principal (if user doesn't know Rust → reject)
    "Rust Backend Engineer"   → Rust is principal
    "Java Developer"          → Java is principal (if user doesn't have Java → reject)
    "React Developer"         → React is in the JS family (user has JavaScript → OK)
    "PHP/Laravel Developer"   → PHP in profile + Symfony is PHP family → OK
    "Backend Developer"       → no technology token extracted → no principal skill
    "Python/Rust Developer"   → Python OK, Rust missing → reject
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from src.requirements.vocabulary import _norm as _vocab_norm

if TYPE_CHECKING:
    from src.requirements.vocabulary import TechnologyVocabulary

# ---------------------------------------------------------------------------
# Compiled-pattern cache
#
# 2026-09-05 profiling (scripts/profile_requirements_gate.py) found that
# re.compile() alone accounted for 82% of the entire requirements_gate
# stage's wall time (98.7s of 121s over 4,000 real jobs) — NOT matching
# work. The cause: _extract_tech_tokens_from_title and
# _is_direct_ou_alternative build a fresh pattern STRING per (variant,
# known-skill) combination and call the module-level re.search(pattern,
# text), which compiles-and-caches internally but with a small, bounded
# cache — the combinatorial variety of dynamically-built pattern strings
# here (variants x the user's expanded known-skill set) evicts that cache
# constantly, so the same pattern gets recompiled over and over across jobs
# even though the full set of possible patterns is fixed for the lifetime
# of a single RequirementExtractor (it depends only on the technology
# vocabulary, fixed for the run, and the user's profile skills, which don't
# change per-job). An unbounded cache here is safe: entry count is bounded by
# vocabulary size, not by the number of jobs processed.
#
# This is a pure memoization layer — same pattern string + same flags always
# returns the same compiled Pattern, so match results are byte-for-byte
# identical to calling re.search/re.compile directly. It changes nothing
# about *what* matches, only how often the same regex gets compiled.
_COMPILED_PATTERN_CACHE: dict[tuple[str, int], "re.Pattern[str]"] = {}


def _cached_search(pattern: str, text: str, flags: int = 0) -> "re.Match[str] | None":
    """re.search(pattern, text, flags), but reusing a compiled Pattern
    across calls instead of relying on re's own bounded internal cache."""
    key = (pattern, flags)
    compiled = _COMPILED_PATTERN_CACHE.get(key)
    if compiled is None:
        compiled = re.compile(pattern, flags)
        _COMPILED_PATTERN_CACHE[key] = compiled
    return compiled.search(text)

# ---------------------------------------------------------------------------
# Technology vocabulary
#
# The words (languages and their spellings, language families, platform
# tools, framework -> language links, title role words, skill aliases and the
# rules for short or glued tokens) live in the line-of-work preset that
# enables the technology checks: ``requirements.technologies`` in
# ``config/presets/it.yaml`` (#266). This module only matches them.
# ---------------------------------------------------------------------------


def resolve_vocabulary(vocabulary: "TechnologyVocabulary | None" = None) -> "TechnologyVocabulary":
    """``vocabulary``, or the app's own list (the shipped presets) when None."""
    if vocabulary is not None:
        return vocabulary
    from src.discovery.presets import app_technology_vocabulary  # lazy: discovery imports collectors

    return app_technology_vocabulary()


# A source's skill value longer than this is a sentence (France Travail's task descriptions,
# "Configurer le poste de travail aux besoins de l'utilisateur"), not a skill. Used where no
# technology list applies: a profile outside IT (Stats page, Skills page; Phase B B10, P-018).
MAX_SKILL_WORDS = 5
MAX_SKILL_CHARS = 40


def is_skill_label(
    value: str, *, technologies_only: bool, vocabulary: "TechnologyVocabulary | None" = None
) -> bool:
    """Whether a lower-cased ``jobs.skills`` value counts as a skill on the Stats and Skills pages:
    a known technology name when the profile's preset limits skills to technologies (IT), otherwise
    any value that is not sentence-like."""
    if technologies_only:
        return value in resolve_vocabulary(vocabulary).known_technologies
    return bool(value) and len(value) <= MAX_SKILL_CHARS and len(value.split()) <= MAX_SKILL_WORDS


def extract_known_technologies(text: str, vocabulary: "TechnologyVocabulary | None" = None) -> list[str]:
    """Return known technology tokens mentioned anywhere in free-form text.

    Used as a skills fallback during normalization (src/pipeline/normalize.py)
    for sources whose raw payload has no structured skills field (Indeed,
    HelloWork).
    Matches against the same known-technology set the requirements gate and
    Stats page use, minus the vocabulary's ``free_text_excluded`` words
    (technologies that are also ordinary words, which title-only gating
    handles through role-word context), so a job gets tagged with a technology
    only if the pipeline would recognise it as one elsewhere too. A technology listed in the
    vocabulary's ``free_text_context`` is tagged only when one of its qualifiers is also in the
    text (a technology that is also an ordinary word needs IT context, issue #337).
    """
    norm = _norm(text)
    vocab = resolve_vocabulary(vocabulary)
    # ``token in norm`` first: the pattern is the token between boundaries, so it cannot match
    # without it, and the substring test is far cheaper than the regex search.
    context = vocab.free_text_context_patterns
    return sorted(
        token for token, pattern in vocab.free_text_patterns
        if token in norm and pattern.search(norm) and ((ctx := context.get(token)) is None or ctx.search(norm))
    )


def _norm(text: str) -> str:
    """Lowercase + strip diacritics."""
    return _vocab_norm(text)


def _normalize_user_skills(
    user_skills: list[str], vocabulary: "TechnologyVocabulary | None" = None
) -> set[str]:
    """Return a set of normalized, lower-case user skill tokens (plus the vocabulary's aliases)."""
    aliases = resolve_vocabulary(vocabulary).alias_map
    normalized: set[str] = set()
    for skill in user_skills:
        key = _norm(skill.strip())
        normalized.add(key)
        normalized.update(aliases.get(key, ()))
    return normalized


def _user_knows_tech(
    tech_canonical: str,
    tech_variants: "set[str] | frozenset[str]",
    user_skills_norm: set[str],
    vocabulary: "TechnologyVocabulary | None" = None,
) -> bool:
    """Return True when the user's profile covers the given technology.

    Checks direct presence AND language-family relationships.
    """
    # Direct match
    if tech_canonical in user_skills_norm:
        return True
    for variant in tech_variants:
        if variant in user_skills_norm:
            return True

    # Language-family lookup: does the user know a parent language?
    for parent_lang, family_members in resolve_vocabulary(vocabulary).families:
        if parent_lang in user_skills_norm:
            # User knows this parent — check if the tech is in its family
            if tech_canonical in family_members:
                return True
            for variant in tech_variants:
                if variant in family_members:
                    return True

    return False


def _extract_tech_tokens_from_title(
    title_norm: str, vocabulary: "TechnologyVocabulary"
) -> list[tuple[str, frozenset[str]]]:
    """Extract known technology tokens from a normalized title.

    Returns a list of (canonical_name, variants) tuples for each tech found.
    A language (or a framework implying one) counts only when the title also
    contains a title role word. The role-adjacent rules (short tokens such as
    R) do not need one elsewhere in the title: they match a role word right
    next to the token or a slash pairing with a partner technology
    ("R / Python" counts without any role word). The attached-suffix rules
    (a token glued to a role word, e.g. "Développeur.net") need that role word.
    """
    v = vocabulary
    found: list[tuple[str, frozenset[str]]] = []
    has_role = v.role_pattern is not None and v.role_pattern.search(title_norm) is not None

    for canonical, variants in v.languages:
        # Role-adjacent languages (too short to match alone) are handled below.
        if canonical in v.role_adjacent_names or not has_role:
            continue
        for variant in variants:
            # Word-boundary match (handles "C++" with escaped chars)
            escaped = re.escape(variant)
            pattern = r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])"
            if _cached_search(pattern, title_norm):
                found.append((canonical, variants))
                break

    # Short languages: only when immediately adjacent to one of their role
    # words or slash-paired with a partner technology (not gated by has_role).
    for canonical, patterns in v.role_adjacent_patterns:
        if any(p.search(title_norm) for p in patterns):
            found.append((canonical, v.variants_of(canonical)))

    # Frameworks that imply a parent language the user may be missing.
    if has_role:
        for fw_token, lang_canonical in v.framework_languages:
            escaped = re.escape(fw_token)
            pat = r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])"
            if _cached_search(pat, title_norm):
                # Only flag if the user doesn't have the parent language at all
                # (this is checked later, but we surface the canonical language)
                if not any(c == lang_canonical for c, _ in found):
                    found.append((lang_canonical, v.variants_of(lang_canonical)))

    # Tokens glued to a role word, where the standard lookbehind fails because
    # a letter immediately precedes the token. Restricted to role words so
    # domain names do not produce false positives.
    for canonical, suffix_pattern in v.attached_suffix_patterns:
        if not any(c == canonical for c, _ in found) and suffix_pattern.search(title_norm):
            found.append((canonical, v.variants_of(canonical)))

    return found


def _expand_known_tokens(
    user_skills_norm: set[str], vocabulary: "TechnologyVocabulary | None" = None
) -> set[str]:
    """Return all tech tokens the user knows (direct + language-family expansion)."""
    known: set[str] = set(user_skills_norm)
    for parent_lang, family in resolve_vocabulary(vocabulary).families:
        if parent_lang in user_skills_norm:
            known |= family
    return known


def _is_direct_ou_alternative(
    variants: "set[str] | frozenset[str]",
    title_norm: str,
    user_skills_norm: set[str],
    vocabulary: "TechnologyVocabulary | None" = None,
) -> bool:
    """Return True if the tech is directly 'X ou/or Y' or 'Y ou/or X' with a known skill.

    Only matches when "ou" or "or" directly connects the two tokens — "/" is treated
    as AND and does NOT trigger this (most slash-separated titles are AND relationships).
    """
    known_tokens = _expand_known_tokens(user_skills_norm, vocabulary)
    for variant in variants:
        v_esc = re.escape(variant)
        for known in known_tokens:
            if len(known) <= 1:
                continue
            k_esc = re.escape(known)
            p1 = r"(?<![a-z0-9])" + v_esc + r"(?![a-z0-9])\s+(?:ou|or)\s+(?<![a-z0-9])" + k_esc + r"(?![a-z0-9])"
            p2 = r"(?<![a-z0-9])" + k_esc + r"(?![a-z0-9])\s+(?:ou|or)\s+(?<![a-z0-9])" + v_esc + r"(?![a-z0-9])"
            if _cached_search(p1, title_norm, re.I) or _cached_search(p2, title_norm, re.I):
                return True
    return False


def _detect_principal_skill_mismatches(
    title: str,
    user_skills: list[str],
    vocabulary: "TechnologyVocabulary | None" = None,
) -> tuple[list[str], list[str]]:
    """Core logic — returns (hard_mismatches, or_alternatives)."""
    if not title:
        return [], []

    vocab = resolve_vocabulary(vocabulary)
    title_norm = _norm(title)
    user_skills_norm = _normalize_user_skills(user_skills, vocab)
    tech_tokens = _extract_tech_tokens_from_title(title_norm, vocab)
    if not tech_tokens:
        return [], []

    hard: list[str] = []
    or_alts: list[str] = []

    for canonical, variants in tech_tokens:
        if _user_knows_tech(canonical, variants, user_skills_norm, vocab):
            continue
        if _is_direct_ou_alternative(variants, title_norm, user_skills_norm, vocab):
            or_alts.append(canonical)
        else:
            hard.append(canonical)

    return hard, or_alts


def detect_missing_principal_skills(
    title: str,
    user_skills: list[str],
    vocabulary: "TechnologyVocabulary | None" = None,
) -> list[str]:
    """Return technologies that are principal in the job title but absent from profile.

    Technologies that appear directly 'X ou/or Y' with a known user skill are
    excluded — they are genuine OR alternatives and should not trigger hard rejection.
    """
    hard, _ = _detect_principal_skill_mismatches(title, user_skills, vocabulary)
    return hard


def detect_missing_principal_skills_with_or(
    title: str,
    user_skills: list[str],
    vocabulary: "TechnologyVocabulary | None" = None,
) -> tuple[list[str], list[str]]:
    """Return (hard_mismatches, or_alternatives) for the job title.

    hard_mismatches:  unknown techs that are clearly principal → hard reject
    or_alternatives:  unknown techs directly 'X ou Y' with a known skill → flag only
    """
    return _detect_principal_skill_mismatches(title, user_skills, vocabulary)
