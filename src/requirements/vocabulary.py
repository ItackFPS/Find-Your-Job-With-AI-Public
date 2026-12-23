"""Technology vocabulary of the requirements gate, read from a line-of-work preset.

The words themselves live in ``config/presets/<name>.yaml`` under ``requirements.technologies``
(the IT preset ships them); this module holds no profession-specific word. It parses that block,
merges the blocks of several presets and precompiles the patterns the gate matches with, once per
vocabulary.

Standard library only: ``src.discovery.presets`` imports this module, and the gate's modules reach
the presets loader lazily (``principal_skill.resolve_vocabulary``).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable

def _norm(text: str) -> str:
    """Lowercase + strip diacritics (ASCII text has none: same result as the full fold)."""
    if text.isascii():
        return text.lower()
    nfd = unicodedata.normalize("NFD", text)
    # No character below U+0300 is a combining mark: skip the category lookup for them.
    return "".join(c for c in nfd if c < "\u0300" or unicodedata.category(c) != "Mn").lower()


def _alternation(words: Iterable[str]) -> str:
    return "|".join(re.escape(w) for w in words)


@dataclass(frozen=True, eq=False)
class TechnologyVocabulary:
    """One technology word list (see ``config/presets/it.yaml`` for the meaning of each key).

    Key order of ``languages`` is kept (the order of rejection reasons follows it); variants and
    family members are unordered sets, as they always were.
    """

    languages: tuple[tuple[str, frozenset[str]], ...] = ()
    families: tuple[tuple[str, frozenset[str]], ...] = ()
    platforms: frozenset[str] = frozenset()
    framework_languages: tuple[tuple[str, str], ...] = ()
    title_role_words: tuple[str, ...] = ()
    # (language, role words, slash partners)
    role_adjacent: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = ()
    # (language, role words)
    attached_suffix: tuple[tuple[str, tuple[str, ...]], ...] = ()
    skill_aliases: tuple[tuple[str, tuple[str, ...]], ...] = ()
    free_text_excluded: frozenset[str] = frozenset()
    # (technology, qualifiers): tagged from free text only when a qualifier is in the same text.
    free_text_context: tuple[tuple[str, tuple[str, ...]], ...] = ()

    # Derived once in __post_init__.
    known_technologies: frozenset[str] = field(init=False)
    language_variants: dict[str, frozenset[str]] = field(init=False)
    alias_map: dict[str, tuple[str, ...]] = field(init=False)
    role_adjacent_names: frozenset[str] = field(init=False)
    role_pattern: re.Pattern[str] | None = field(init=False)
    role_adjacent_patterns: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = field(init=False)
    attached_suffix_patterns: tuple[tuple[str, re.Pattern[str]], ...] = field(init=False)
    free_text_patterns: tuple[tuple[str, re.Pattern[str]], ...] = field(init=False)
    free_text_context_patterns: dict[str, re.Pattern[str]] = field(init=False)

    def __post_init__(self) -> None:
        known: set[str] = set()
        for canonical, variants in self.languages:
            known.add(canonical)
            known.update(variants)
        for canonical, related in self.families:
            known.add(canonical)
            known.update(related)
        known.update(self.platforms)
        set_ = object.__setattr__
        set_(self, "known_technologies", frozenset(known))
        set_(self, "language_variants", dict(self.languages))
        set_(self, "alias_map", dict(self.skill_aliases))
        set_(self, "role_adjacent_names", frozenset(name for name, _r, _p in self.role_adjacent))
        # An empty word list never builds a pattern: "\b(?:)\b" would match every title.
        set_(self, "role_pattern", (
            re.compile(r"\b(?:" + _alternation(self.title_role_words) + r")\b", re.I)
            if self.title_role_words else None
        ))
        adjacent: list[tuple[str, tuple[re.Pattern[str], ...]]] = []
        for token, roles, partners in self.role_adjacent:
            tok = re.escape(token)
            patterns: list[re.Pattern[str]] = []
            if roles:
                alt = _alternation(roles)
                patterns.append(re.compile(r"\b(?:" + alt + r")\s+" + tok + r"\b(?!&)", re.I))
                patterns.append(re.compile(r"\b" + tok + r"\b(?!&)\s+(?:" + alt + r")\b", re.I))
            for partner in partners:
                p = re.escape(partner)
                patterns.append(re.compile(r"\b" + tok + r"\s*/\s*" + p + r"\b", re.I))
                patterns.append(re.compile(r"\b" + p + r"\s*/\s*" + tok + r"\b(?!&)", re.I))
            if patterns:
                adjacent.append((token, tuple(patterns)))
        set_(self, "role_adjacent_patterns", tuple(adjacent))
        set_(self, "attached_suffix_patterns", tuple(
            (token, re.compile(r"(?:" + _alternation(roles) + r")" + re.escape(token) + r"\b(?![a-z0-9.])", re.I))
            for token, roles in self.attached_suffix
            if roles
        ))
        set_(self, "free_text_patterns", tuple(
            (token, re.compile(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])"))
            for token in sorted(known)
            if token not in self.free_text_excluded
        ))
        set_(self, "free_text_context_patterns", {
            token: re.compile(r"(?<![a-z0-9])(?:" + _alternation(qualifiers) + r")(?![a-z0-9])")
            for token, qualifiers in self.free_text_context
            if qualifiers
        })

    def variants_of(self, language: str) -> frozenset[str]:
        """Spelling variants of ``language``, or the name alone when the list does not have it."""
        return self.language_variants.get(language) or frozenset({language})


EMPTY_VOCABULARY = TechnologyVocabulary()


# ---------------------------------------------------------------------------
# Parsing (tolerant: wrong types are dropped, never raise)
# ---------------------------------------------------------------------------


def _words(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return ()
    out: list[str] = []
    for item in value:
        if isinstance(item, (str, int)) and not isinstance(item, bool):
            word = _norm(str(item).strip())
            if word and word not in out:
                out.append(word)
    return tuple(out)


def _word_sets(value: Any) -> tuple[tuple[str, frozenset[str]], ...]:
    if not isinstance(value, dict):
        return ()
    out: list[tuple[str, frozenset[str]]] = []
    for key, members in value.items():
        name = _norm(str(key).strip())
        if name:
            out.append((name, frozenset(_words(members))))
    return tuple(out)


def _role_rules(value: Any, *, with_partners: bool) -> list[tuple[str, tuple[str, ...], tuple[str, ...]]]:
    if not isinstance(value, dict):
        return []
    out = []
    for key, rule in value.items():
        name = _norm(str(key).strip())
        if not name:
            continue
        rule = rule if isinstance(rule, dict) else {}
        partners = _words(rule.get("slash_partners")) if with_partners else ()
        out.append((name, _words(rule.get("role_words")), partners))
    return out


def parse_technologies(raw: Any) -> TechnologyVocabulary | None:
    """The ``requirements.technologies`` block of a preset, or None when it has no usable
    ``languages`` (absent, not a mapping, or no language) — callers then use the app's list."""
    if not isinstance(raw, dict):
        return None
    languages = tuple((name, variants) for name, variants in _word_sets(raw.get("languages")))
    if not languages:
        return None
    frameworks: list[tuple[str, str]] = []
    if isinstance(raw.get("framework_languages"), dict):
        for key, lang in raw["framework_languages"].items():
            if not isinstance(lang, str):
                continue
            fw, target = _norm(str(key).strip()), _norm(lang.strip())
            if fw and target:
                frameworks.append((fw, target))
    return TechnologyVocabulary(
        languages=languages,
        families=_word_sets(raw.get("families")),
        platforms=frozenset(_words(raw.get("platforms"))),
        framework_languages=tuple(frameworks),
        title_role_words=_words(raw.get("title_role_words")),
        role_adjacent=tuple(_role_rules(raw.get("role_adjacent_languages"), with_partners=True)),
        attached_suffix=tuple(
            (name, roles) for name, roles, _p in _role_rules(raw.get("attached_suffix_languages"), with_partners=False)
        ),
        skill_aliases=tuple(_alias_items(raw.get("skill_aliases"))),
        free_text_excluded=frozenset(_words(raw.get("free_text_excluded"))),
        free_text_context=tuple(
            (name, qualifiers) for name, qualifiers in _alias_items(raw.get("free_text_context")) if qualifiers
        ),
    )


def _alias_items(value: Any) -> list[tuple[str, tuple[str, ...]]]:
    if not isinstance(value, dict):
        return []
    out = []
    for key, aliases in value.items():
        name = _norm(str(key).strip())
        if name:
            out.append((name, _words(aliases)))
    return out


# ---------------------------------------------------------------------------
# Merging several presets' lists
# ---------------------------------------------------------------------------


def _merge_sets(parts: Iterable[tuple[tuple[str, Iterable[str]], ...]]) -> tuple[tuple[str, frozenset[str]], ...]:
    merged: dict[str, set[str]] = {}
    for part in parts:
        for key, members in part:
            merged.setdefault(key, set()).update(members)
    return tuple((k, frozenset(v)) for k, v in merged.items())


def _merge_words(parts: Iterable[Iterable[str]]) -> tuple[str, ...]:
    out: list[str] = []
    for part in parts:
        for word in part:
            if word not in out:
                out.append(word)
    return tuple(out)


def merge(vocabularies: Iterable[TechnologyVocabulary]) -> TechnologyVocabulary:
    """Union of several lists. Key order is first-seen; a framework keeps its first-seen language."""
    vocabs = list(vocabularies)
    if not vocabs:
        return EMPTY_VOCABULARY
    if len(vocabs) == 1:
        return vocabs[0]
    frameworks: dict[str, str] = {}
    for v in vocabs:
        for fw, lang in v.framework_languages:
            frameworks.setdefault(fw, lang)
    adjacent: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
    for v in vocabs:
        for name, roles, partners in v.role_adjacent:
            old_roles, old_partners = adjacent.get(name, ((), ()))
            adjacent[name] = (_merge_words([old_roles, roles]), _merge_words([old_partners, partners]))
    suffix: dict[str, tuple[str, ...]] = {}
    for v in vocabs:
        for name, roles in v.attached_suffix:
            suffix[name] = _merge_words([suffix.get(name, ()), roles])
    context: dict[str, tuple[str, ...]] = {}
    for v in vocabs:
        for name, qualifiers in v.free_text_context:
            context[name] = _merge_words([context.get(name, ()), qualifiers])
    return TechnologyVocabulary(
        languages=_merge_sets(v.languages for v in vocabs),
        families=_merge_sets(v.families for v in vocabs),
        platforms=frozenset().union(*(v.platforms for v in vocabs)),
        framework_languages=tuple(frameworks.items()),
        title_role_words=_merge_words(v.title_role_words for v in vocabs),
        role_adjacent=tuple((name, roles, partners) for name, (roles, partners) in adjacent.items()),
        attached_suffix=tuple(suffix.items()),
        skill_aliases=tuple(
            (k, tuple(sorted(v))) for k, v in _merge_sets(v.skill_aliases for v in vocabs)
        ),
        free_text_excluded=frozenset().union(*(v.free_text_excluded for v in vocabs)),
        free_text_context=tuple(context.items()),
    )
