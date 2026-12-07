"""Structured requirement extraction from job postings (deterministic, no network calls).

The heuristic extractor handles:
  - Education level + importance (regex patterns for French & English)
  - Principal skill detection from job title
  - Minimum experience (delegated to ``experience.py`` — deterministic-only
    by design, see ``ExperienceRequirement``'s docstring)
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from src.models.job import Job
from src.requirements.education import extract_education
from src.requirements.experience import extract_experience
from src.requirements.models import (
    Importance,
    JobRequirements,
    SkillRequirement,
)
from src.requirements.principal_skill import (
    _user_knows_tech,
    _normalize_user_skills,
    _norm as _norm_skill,
    detect_missing_principal_skills_with_or,
    resolve_vocabulary,
)

if TYPE_CHECKING:
    from src.requirements.vocabulary import TechnologyVocabulary

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Mandatory skill signals in description
# Used to detect when the description explicitly flags a skill as required.
# ---------------------------------------------------------------------------

# Patterns that, when appearing in close proximity to a skill mention,
# indicate the skill is MANDATORY.
_DESC_MANDATORY_PHRASES = [
    re.compile(r"\bimpératif\b", re.I),
    re.compile(r"\bimperatif\b", re.I),
    re.compile(r"\bobligatoire\b", re.I),
    re.compile(r"\bindispensable\b", re.I),
    re.compile(r"\bexig[eé]\b", re.I),
    re.compile(r"\bnécessaire\b", re.I),
    re.compile(r"\bnecessaire\b", re.I),
    re.compile(r"\bmandatory\b", re.I),
    re.compile(r"\bessen(?:tiel|tially?)\b", re.I),
    re.compile(r"\brequis\b", re.I),
    re.compile(r"\brequired\b", re.I),
    re.compile(r"\bmust\s+have\b", re.I),
    re.compile(r"\bmust[-\s]have\b", re.I),
]

# Patterns indicating the skill is PREFERRED / optional.
_DESC_PREFERRED_PHRASES = [
    re.compile(r"\bsouhait[eé][e]?\b", re.I),
    re.compile(r"\bid[eé]alement\b", re.I),
    re.compile(r"\bde\s+pr[eé]f[eé]rence\b", re.I),
    re.compile(r"\bappr[eé]ci[eé]\b", re.I),
    re.compile(r"\bun\s+plus\b", re.I),
    re.compile(r"\ba\s+plus\b", re.I),
    re.compile(r"\bnice\s+to\s+have\b", re.I),
    re.compile(r"\bpreferred\b", re.I),
    re.compile(r"\bideally\b", re.I),
    re.compile(r"\bdesirable\b", re.I),
    re.compile(r"\bserait\s+un\s+atout\b", re.I),
    re.compile(r"\bun\s+atout\b", re.I),
    re.compile(r"\bbienvenu[e]?\b", re.I),
    re.compile(r"\bbonus\b", re.I),
    re.compile(r"\boptionnel\b", re.I),
]


class RequirementExtractor:
    """Extracts structured requirements from a job posting.

    Uses fast, deterministic heuristic extraction.

    Args:
        user_skills:  The candidate's skills from their profile (plain strings).
        technology_gate: Whether the technology word list may reject offers:
                      True for profiles a line-of-work preset with
                      ``requirements.technology_gate`` applies to (IT today,
                      see ``src.discovery.presets.technology_vocabulary``).
                      When False the title and description paths find no
                      technology.
        vocabulary:   The technology word list (``requirements.technologies`` of
                      the profile's preset). None: the app's own list (shipped
                      presets), also used for the skill-alias and language-family
                      "known" checks of profiles without technology checks.
    """

    def __init__(
        self,
        user_skills: list[str],
        technology_gate: bool = True,
        vocabulary: TechnologyVocabulary | None = None,
    ):
        self._user_skills = user_skills
        self._technology_gate = technology_gate
        self._vocab = resolve_vocabulary(vocabulary)
        # Precomputed once per instance — user_skills is fixed for the instance's
        # entire lifetime (one RequirementExtractor is built per pipeline run and
        # reused across every job; see orchestrator.py). Performance-only caching:
        # identical values to what _normalize_user_skills()/_user_knows_tech()
        # would recompute from scratch inside _extract_skill_importance() on every
        # single call otherwise.
        self._user_skills_norm = _normalize_user_skills(user_skills, self._vocab)
        self._effective_core_languages: list[tuple[str, frozenset[str]]] = [
            (canonical, variants)
            for canonical, variants in self._vocab.languages
            if canonical not in self._vocab.role_adjacent_names
            and not _user_knows_tech(canonical, variants, self._user_skills_norm, self._vocab)
        ] if technology_gate else []

    def extract(self, job: Job) -> JobRequirements:
        """Extract structured requirements for a single job."""
        return self._extract_heuristic(job)

    # ------------------------------------------------------------------
    # Heuristic extractor
    # ------------------------------------------------------------------

    def _extract_heuristic(self, job: Job) -> JobRequirements:
        """Fast regex + vocabulary extraction (no network calls)."""
        text = f"{job.title or ''}\n{(job.description or '')[:5000]}"

        education = extract_education(text)
        experience = extract_experience((job.description or "")[:5000])

        principal_mismatches: list[str] = []
        or_alternatives: list[str] = []
        if self._technology_gate:
            principal_mismatches, or_alternatives = detect_missing_principal_skills_with_or(
                job.title or "", self._user_skills, vocabulary=self._vocab
            )

        # Extract skill importance signals from description (first 3000 chars)
        desc = (job.description or "")[:3000]
        skills = self._extract_skill_importance(job.title or "", desc, job.skills or [])

        return JobRequirements(
            education=education,
            experience=experience,
            skills=skills,
            principal_skill_mismatches=principal_mismatches,
            title_or_alternatives=or_alternatives,
            occupation_title=job.title,
            extraction_method="heuristic",
        )

    # Centrality signals — patterns indicating the skill is the PRIMARY focus.
    _CENTRALITY_PHRASES = [
        re.compile(r"\bprincipalement\b", re.I),
        re.compile(r"\bprimarily\b", re.I),
        re.compile(r"\bmainly\b", re.I),
        re.compile(r"\bessentiellement\b", re.I),
        re.compile(r"\bnotre\s+stack\s+(?:est|principale|repose)\b", re.I),
        re.compile(r"\bour\s+(?:main\s+)?(?:stack|language|tech)\b", re.I),
        re.compile(r"\bwe\s+(?:build|work)\s+(?:primarily|mainly|exclusively)\b", re.I),
    ]

    def _extract_skill_importance(
        self,
        title: str,
        description: str,
        job_skills_tags: list[str],
    ) -> list[SkillRequirement]:
        """Detect known technologies missing from profile that have mandatory signals.

        For each unknown technology token found in the description:
        - Score centrality using: title presence, frequency, "mainly/principalement"
          context, and experience-years wording.
        - centrality >= 5 → is_principal=True,  MANDATORY  → hard reject in gate
        - centrality 2-4 → is_principal=False, MANDATORY  → 40% score penalty
        - centrality <= 1 → is_principal=False, UNKNOWN   → flagged only (no penalty)

        Also adds job_skills_tags with UNKNOWN importance for downstream consumers.
        """
        skills: list[SkillRequirement] = []
        seen: set[str] = set()

        if description:
            desc_lower = _norm_skill(description)
            title_lower = _norm_skill(title)

            for canonical, variants in self._effective_core_languages:
                # Find all positions in description
                positions: list[int] = []
                for variant in variants:
                    # Cheap substring pre-check: the regex below requires this
                    # exact literal substring to be present, so when it's
                    # absent the regex is mathematically guaranteed to find
                    # zero matches — skip the compile+scan entirely. Most
                    # tracked technologies do not appear in any given job
                    # description at all, so this eliminates the bulk of the
                    # wasted regex work without changing which matches are
                    # ultimately found.
                    if variant not in desc_lower:
                        continue
                    escaped = re.escape(variant)
                    pat = r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])"
                    for m in re.finditer(pat, desc_lower):
                        positions.append(m.start())

                if not positions:
                    continue

                # Check for mandatory signal near any occurrence (150-char window)
                mandatory_pos: list[int] = []
                for pos in positions:
                    window = description[max(0, pos - 150):pos + 150]
                    # Skip negations: "not", "no", "sans", "without", "except"
                    pre = description[max(0, pos - 30):pos]
                    if re.search(r"\b(?:not|no|sans|without|except|jamais|never)\b", pre, re.I):
                        continue
                    if any(p.search(window) for p in _DESC_MANDATORY_PHRASES):
                        mandatory_pos.append(pos)

                if not mandatory_pos:
                    continue

                # Score centrality
                centrality = 0

                # Signal 1: tech in title (+3 — strongest signal)
                for variant in variants:
                    if variant not in title_lower:
                        continue
                    escaped = re.escape(variant)
                    pat = r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])"
                    if re.search(pat, title_lower):
                        centrality += 3
                        break

                # Signal 2: frequency in description
                freq = len(positions)
                if freq >= 5:
                    centrality += 3
                elif freq >= 3:
                    centrality += 2
                elif freq >= 2:
                    centrality += 1

                # Signal 3: near "principalement"/"mainly"/"our stack" (±200 chars)
                # Guard: if ≥3 other unknown techs appear in the same window, it's a
                # company-stack listing ("our stack is Rails, Java, Python, Kotlin, Swift…"),
                # not a principal-focus phrase — skip the +2 for each individual tech.
                for pos in positions:
                    window = description[max(0, pos - 200):pos + 200]
                    if any(p.search(window) for p in self._CENTRALITY_PHRASES):
                        window_lower = window.lower()
                        other_unknown_in_window = 0
                        for other_can, other_vars in self._effective_core_languages:
                            if other_can == canonical:
                                continue
                            for ov in other_vars:
                                # Same substring pre-check as the outer scan,
                                # applied to the much smaller ~400-char window.
                                if ov not in window_lower:
                                    continue
                                ep = re.escape(ov)
                                op = r"(?<![a-z0-9])" + ep + r"(?![a-z0-9])"
                                if re.search(op, window_lower):
                                    other_unknown_in_window += 1
                                    break
                            # Only the < 3 comparison below is ever observed —
                            # once the count reaches 3 the outcome is decided
                            # and further counting cannot change it.
                            if other_unknown_in_window >= 3:
                                break
                        if other_unknown_in_window < 3:
                            centrality += 2
                        break

                # Signal 4: high experience years requested near the tech
                for pos in mandatory_pos:
                    window = description[max(0, pos - 150):pos + 150]
                    if re.search(r"\b[5-9]\s*(?:ans?|years?)\b", window, re.I):
                        centrality += 2
                        break
                    if re.search(r"\b[3-4]\s*(?:ans?|years?)\b", window, re.I):
                        centrality += 1
                        break

                raw_snippet = description[
                    max(0, mandatory_pos[0] - 50): mandatory_pos[0] + 50
                ].strip()

                if centrality >= 5:
                    importance = Importance.MANDATORY
                    is_principal = True
                elif centrality >= 2:
                    importance = Importance.MANDATORY
                    is_principal = False
                else:
                    importance = Importance.UNKNOWN
                    is_principal = False

                seen.add(canonical)
                skills.append(SkillRequirement(
                    skill=canonical,
                    importance=importance,
                    is_principal=is_principal,
                    raw_text=raw_snippet,
                ))

        # Add job-tagged skills with UNKNOWN importance (for downstream consumers).
        for skill in job_skills_tags:
            sk = skill.strip()
            if sk and sk.lower() not in seen:
                seen.add(sk.lower())
                skills.append(SkillRequirement(skill=sk, importance=Importance.UNKNOWN))

        return skills
