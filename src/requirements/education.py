"""Education level normalization and extraction from job descriptions.

French education system (Bac+N) and English equivalents are both handled.
The extractor returns the education requirement with its importance level.
"""

from __future__ import annotations

import re
import unicodedata

from src.requirements.models import (
    EducationKind,
    EducationRequirement,
    EvidenceSpan,
    Importance,
)

# ---------------------------------------------------------------------------
# Normalized Bac+N hierarchy (integer comparison: higher = more educated)
# ---------------------------------------------------------------------------

# Map of canonical key → Bac+N integer level.
# Used for comparing user max_education vs job requirement.
EDUCATION_LEVEL_MAP: dict[str, int] = {
    # French levels
    "bac": 0,
    "bac+1": 1,
    "bac+2": 2,
    "bts": 2,
    "dut": 2,
    "deust": 2,
    "deug": 2,
    "but": 3,
    "licence pro": 3,
    "cap": -1,
    "bep": -1,
    "bac+3": 3,
    "licence": 3,
    "bachelor": 3,
    "bac+4": 4,
    "master 1": 4,
    "m1": 4,
    "maitrise": 4,
    "bac+5": 5,
    "master": 5,
    "master 2": 5,
    "m2": 5,
    "msc": 5,
    "dea": 5,
    "dess": 5,
    "ingenieur": 5,
    "grande ecole": 5,
    "bac+8": 8,
    "doctorat": 8,
    "phd": 8,
    # English levels
    "high school": 0,
    "hnd": 2,
    "hnc": 2,
    "associate": 2,
    "bs": 3,
    "ba": 3,
    "bsc": 3,
    "ms": 5,
    "mba": 5,
    "doctorate": 8,
}


def parse_education_level(text: str) -> int | None:
    """Return the Bac+N integer for a normalized education string, or None."""
    key = _norm(text.strip())
    # Direct lookup
    if key in EDUCATION_LEVEL_MAP:
        return EDUCATION_LEVEL_MAP[key]
    # Handle "bac+N" variants written without exact spaces
    m = re.match(r"bac\s*\+?\s*(\d)", key)
    if m:
        return int(m.group(1))
    return None


# ---------------------------------------------------------------------------
# Regex patterns: (pattern, Bac+N level, display label)
# Order matters — more specific patterns before generic ones.
# ---------------------------------------------------------------------------

# ASCII ', typographic ’ (U+2019) and ‘ (U+2018): postings copied from websites or
# word processors use all three (issue #33).
_APOS = "['’‘]"


_EDUCATION_PATTERNS: list[tuple[re.Pattern[str], int, str]] = [
    # ── Bac+N explicit notation ──────────────────────────────────────────
    (re.compile(r"bac\s*\+\s*8", re.I), 8, "Bac+8"),
    (re.compile(r"bac\s*\+\s*5", re.I), 5, "Bac+5"),
    (re.compile(r"bac\s*\+\s*4", re.I), 4, "Bac+4"),
    (re.compile(r"bac\s*\+\s*3", re.I), 3, "Bac+3"),
    (re.compile(r"bac\s*\+\s*2", re.I), 2, "Bac+2"),
    (re.compile(r"bac\s*\+\s*1", re.I), 1, "Bac+1"),
    (re.compile(r"\bbac\b(?!\s*\+)", re.I), 0, "Bac"),

    # ── French qualifications ────────────────────────────────────────────
    # PhD / Doctorat (before Master to avoid matching "Docteur en Master")
    (re.compile(r"\bdoctorat\b", re.I), 8, "Doctorat"),
    (re.compile(r"\bph\.?d\b", re.I), 8, "PhD"),

    # Diplôme d'ingénieur / grandes écoles → Bac+5
    (re.compile(r"dipl[oô]me\s+d" + _APOS + r"ing[eé]nieur", re.I), 5, "Diplôme d'ingénieur"),
    (re.compile(r"\bgrande[s]?\s+[eé]cole[s]?\b", re.I), 5, "Grande école"),
    (re.compile(r"\b[eé]cole\s+d" + _APOS + r"ing[eé]nieur[s]?\b", re.I), 5, "École d'ingénieur"),

    # Master 2 / M2 (before plain Master)
    (re.compile(r"\bmaster\s*2\b", re.I), 5, "Master 2"),
    (re.compile(r"\bm\s*2\b", re.I), 5, "M2"),
    (re.compile(r"\bdea\b", re.I), 5, "DEA"),
    (re.compile(r"\bdess\b", re.I), 5, "DESS"),

    # Master / MSc (generic)
    # Not role/data jargon: "Scrum Master", "Master Data Management (MDM)" (#51).
    (re.compile(r"(?<!scrum\s)\bmaster\b(?!\s+data\s+management\b|\s*\(\s*mdm\b)", re.I), 5, "Master"),
    (re.compile(r"\bmsc\b", re.I), 5, "MSc"),
    (re.compile(r"\bmba\b", re.I), 5, "MBA"),

    # Master 1 / Maîtrise (before Bac+3 Licence)
    (re.compile(r"\bmaster\s*1\b", re.I), 4, "Master 1"),
    (re.compile(r"\bm\s*1\b", re.I), 4, "M1"),
    # "maîtrise de/d'/du/des X" = mastery of a skill, NOT the education degree
    # ("Maîtrise d'Excel requise" must not become a Bac+4 requirement, issue
    # #31). Negative lookahead excludes that usage; "Maîtrise en informatique"
    # and "titulaire d'une Maîtrise" still match.
    (re.compile(r"\bma[îi]trise\b(?!\s+(?:de|du|des)\b|\s+d['’‘])", re.I), 4, "Maîtrise"),

    # Licence / Bachelor (Bac+3)
    (re.compile(r"\blicence\b", re.I), 3, "Licence"),
    (re.compile(r"\bbachelor\b", re.I), 3, "Bachelor"),
    (re.compile(r"\bb\.?sc\b", re.I), 3, "BSc"),
    (re.compile(r"\bb\.?[as]\b(?!\s*\+)", re.I), 3, "BA/BS"),

    # BTS / DUT / DEUST (Bac+2)
    (re.compile(r"\bbts\b", re.I), 2, "BTS"),
    (re.compile(r"\bdut\b", re.I), 2, "DUT"),
    (re.compile(r"\bdeust\b", re.I), 2, "DEUST"),
    (re.compile(r"\bhnd\b", re.I), 2, "HND"),
    (re.compile(r"\bhnc\b", re.I), 2, "HNC"),
    (re.compile(r"\bdeug\b", re.I), 2, "DEUG"),

    # BUT (bachelor universitaire de technologie, level 6 = Bac+3). Upper case and a
    # degree cue only: "but" is an English word, "BUT DU POSTE" a French heading.
    (re.compile(r"\bB\.?U\.?T\b\.?"), 3, "BUT"),

    # CAP / BEP (level 3, below the Bac = -1). Upper case and a degree cue only
    # ("titulaire d'un CAP"): "CAP" is also the distributed-systems theorem.
    (re.compile(r"\bCAP\b"), -1, "CAP"),
    (re.compile(r"\bBEP\b"), -1, "BEP"),
]

# ---------------------------------------------------------------------------
# Importance modifiers — context scanned in a window around the education term
# ---------------------------------------------------------------------------

_MANDATORY_PATTERNS = [
    re.compile(r"\bminimum\b", re.I),
    re.compile(r"\bau\s+moins\b", re.I),
    re.compile(r"\bau\s+minimum\b", re.I),
    re.compile(r"\brequ[ie]se?\b", re.I),
    re.compile(r"\bobligatoire\b", re.I),
    re.compile(r"\bimpératif\b", re.I),
    re.compile(r"\bimperatif\b", re.I),
    re.compile(r"\brequired\b", re.I),
    re.compile(r"\bmandatory\b", re.I),
    re.compile(r"\bessential\b", re.I),
    re.compile(r"\bexig[eé]\b", re.I),
    re.compile(r"\bnécessaire\b", re.I),
    re.compile(r"\bnecessaire\b", re.I),
    re.compile(r"\bminimum\s+requis\b", re.I),
    re.compile(r"\bniveau\s+minimum\b", re.I),
    # Degree-holding: candidate must hold this diploma
    re.compile(r"\btitulaire\s+d" + _APOS, re.I),
]

# NOTE — "vous préparez un Bac+N" / "en cours de préparation d'un Bac+N"
# ("student-targeting" language) is deliberately NOT in _MANDATORY_PATTERNS
# (nor _PREFERRED_PATTERNS). These phrases describe a candidate who is
# CURRENTLY PURSUING the diploma — typically an apprenticeship/alternance
# posting — not one who already holds it, so it is not equivalent to a
# mandatory-completed requirement. A bare mention with no other qualifier
# therefore falls through _extract_importance's UNKNOWN default (soft
# penalty only, never a hard reject), while an explicit accompanying
# "minimum"/"requis" elsewhere in the same context still independently
# triggers MANDATORY as before. Previously these phrases WERE classified as
# MANDATORY (same bucket as "requis"/"titulaire d'"), which hard-rejected
# real jobs solely because the posting targets students actively enrolled in
# a program — see the 2026-09-05 real-job benchmark's Job 39 finding.

_PREFERRED_PATTERNS = [
    re.compile(r"\bsouhait[eé][e]?\b", re.I),
    re.compile(r"\bid[eé]alement\b", re.I),
    re.compile(r"\bde\s+pr[eé]f[eé]rence\b", re.I),
    re.compile(r"\bpr[eé]f[eé]r[eé][e]?\b", re.I),
    re.compile(r"\bappr[eé]ci[eé][e]?\b", re.I),
    re.compile(r"\bun\s+plus\b", re.I),
    re.compile(r"\ba\s+plus\b", re.I),
    re.compile(r"\bnice\s+to\s+have\b", re.I),
    re.compile(r"\bpreferred\b", re.I),
    re.compile(r"\bideally\b", re.I),
    re.compile(r"\bdesirable\b", re.I),
    re.compile(r"\bou\s+[eé]quivalente?\b", re.I),   # "ou équivalent/équivalente" softens
    re.compile(r"\bou\s+[eé]quivalence\b", re.I),
    re.compile(r"\bou\s+exp[eé]rience\s+[eé]quivalente?\b", re.I),  # "ou expérience équivalente"
    re.compile(r"\bsinon\s+exp[eé]rience\s+[eé]quivalente?\b", re.I),  # "sinon expérience équivalente"
    re.compile(r"\bserait\s+un\s+atout\b", re.I),
    re.compile(r"\bun\s+atout\b", re.I),
    re.compile(r"\bbienvenu[e]?\b", re.I),
]

# Explicitly non-eliminatory wording: the posting says the qualification is
# not a requirement. Matched only in the mention's own sentence (see
# _sentence_bounds), and masked out before the mandatory check so that
# "not required" / "non obligatoire" never read as mandatory cues. A mention
# governed by one is OPTIONAL: no hard reject, no penalty (ADR 0004).
_NOT_STRICTLY = r"(?:forc[eé]ment\s+|n[eé]cessairement\s+|strictement\s+|absolument\s+)?"
_NON_ELIMINATORY_PATTERNS = [
    re.compile(
        r"\b(?:non|pas)\s+(?:un\s+|une\s+)?(?:crit[eè]res?\s+)?[eé]liminatoires?\b", re.I
    ),
    re.compile(
        r"\b(?:non|pas)\s+" + _NOT_STRICTLY
        + r"(?:obligatoires?|requis(?:es)?|requise|exig[eé]e?s?|n[eé]cessaires?"
        r"|indispensables?|imp[eé]ratifs?|imp[eé]ratives?)\b",
        re.I,
    ),
    re.compile(r"\bfacultati(?:f|ve)s?\b", re.I),
    re.compile(r"\boptionnel(?:le)?s?\b", re.I),
    re.compile(
        r"\bnot\s+(?:a\s+|an\s+)?(?:strict\s+|strictly\s+|necessarily\s+)?"
        r"(?:required|mandatory|essential|requirement|prerequisite|eliminatory)\b",
        re.I,
    ),
    re.compile(r"\boptional\b", re.I),
]

# Sentence terminators for the non-eliminatory scope. A dot only ends a
# sentence when followed by whitespace or the end ("B.Sc" stays one word).
_SENTENCE_END = re.compile(r"[.!?;](?=\s|$)|\n|•")

# OR-alternative phrases — subset of _PREFERRED_PATTERNS.
# When present, the candidate may satisfy either the education branch OR the
# alternative (e.g. "ou expérience équivalente"), so no score penalty is due.
# NOTE: this does NOT exempt the requirement from the hard education ceiling
# (see EducationRequirement.is_or_alternative's docstring) — a generic "ou
# équivalent" still names an explicit level and is rejected like any other
# excess. Only the narrower _EXPERIENCE_ALTERNATIVE_PATTERNS subset below
# (professional experience explicitly substituting for the degree) exempts
# the hard ceiling, via is_experience_alternative.
_OR_ALTERNATIVE_PATTERNS = [
    re.compile(r"\bou\s+[eé]quivalente?\b", re.I),
    re.compile(r"\bou\s+[eé]quivalence\b", re.I),
    re.compile(r"\bou\s+exp[eé]rience\s+[eé]quivalente?\b", re.I),
    re.compile(r"\bsinon\s+exp[eé]rience\s+[eé]quivalente?\b", re.I),
]

# Narrower subset of _OR_ALTERNATIVE_PATTERNS: specifically professional
# experience substituting for the degree, never a generic "ou équivalent".
# This is a genuinely different, well-defined substitute path — not just
# softer wording of the same degree requirement — so it DOES exempt the
# requirement from the hard education ceiling.
_EXPERIENCE_ALTERNATIVE_PATTERNS = [
    re.compile(r"\bou\s+exp[eé]rience\s+[eé]quivalente?\b", re.I),
    re.compile(r"\bsinon\s+exp[eé]rience\s+[eé]quivalente?\b", re.I),
]

# Preferred cues that express a wish rather than an equivalence: the level
# is desirable, not required (EducationRequirement.is_desirable).
_DESIRABILITY_PATTERNS = [
    p for p in _PREFERRED_PATTERNS
    if p.pattern not in {q.pattern for q in _OR_ALTERNATIVE_PATTERNS}
]


def _norm(text: str) -> str:
    """Lowercase + strip diacritics."""
    nfd = unicodedata.normalize("NFD", text)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").lower()


_CONTEXT_CHARS = 120

# Punctuation that ends a clause. Only used to split text BETWEEN two
# education mentions (see _clause_bounds) — never to shorten the context of a
# mention that has no neighbour, so "Bac+5. Ce diplôme est obligatoire."
# keeps its existing reading.
_CLAUSE_SEPARATOR = re.compile(r"[,;.!?\n•|]")


# Numeric experience durations ("3 ans", "2 années", "4 years"). Used only as
# clause boundaries for education context (issue #41): a qualifier such as
# "au moins" in "…, vous justifiez d'au moins 3 ans d'expérience" belongs to
# the experience clause, not to a degree in the previous clause. Wordings
# without a number ("expérience significative") are deliberately not
# boundaries — whether a nearby qualifier refers to the degree is ambiguous.
_EXPERIENCE_DURATION = re.compile(
    r"\b[1-9][0-9]?\s*\+?\s*(?:ann?[eé][eé]?es?|ans?|years?)\b", re.I
)


def _clause_bounds(
    text: str,
    match_start: int,
    match_end: int,
    other_spans: list[tuple[int, int]],
    experience_spans: list[tuple[int, int]] | None = None,
) -> tuple[int, int]:
    """Limits of the context window for one education mention.

    A qualifier belongs to the mention in its own clause: when another
    education mention lies within the window and a clause separator sits
    between the two, the window stops at that separator. "Bac+5 souhaité,
    Bac+2 minimum requis." gives Bac+5 " souhaité" and Bac+2 " minimum
    requis." instead of both seeing both qualifiers (issue #19). Mentions
    with no separator between them ("BTS ou DUT requis", "Master (Bac+5)
    souhaité") keep sharing qualifiers, as before. Punctuation inside another
    mention (the dot in "B.Sc") is not a separator.

    ``experience_spans`` (numeric durations such as "3 ans", issue #41) bound
    the window at the separator CLOSEST to the duration: only the clause that
    contains it is cut off, so the degree keeps its own list items and
    softeners ("Bac+5 en électronique, systèmes embarqués, ou équivalent.
    Expérience de 3 ans").
    """
    left = max(0, match_start - _CONTEXT_CHARS)
    right = match_end + _CONTEXT_CHARS

    def separators(lo: int, hi: int) -> list[re.Match[str]]:
        return [
            sep for sep in _CLAUSE_SEPARATOR.finditer(text, lo, hi)
            if not any(start <= sep.start() < end for start, end in other_spans)
        ]

    before = [end for start, end in other_spans if left <= end <= match_start]
    if before:
        found = separators(min(before), match_start)
        if found:
            left = found[-1].end()

    after = [start for start, end in other_spans if match_end <= start <= right]
    if after:
        found = separators(match_end, max(after))
        if found:
            right = found[0].start()

    for exp_start, exp_end in experience_spans or []:
        if match_end <= exp_start <= right:
            found = separators(match_end, exp_start)
            if found:
                right = min(right, found[-1].start())
        elif left <= exp_end <= match_start:
            found = separators(exp_end, match_start)
            if found:
                left = max(left, found[0].end())

    return left, right


# ---------------------------------------------------------------------------
# Held / enrolled / preparing (issue #40)
# ---------------------------------------------------------------------------

# A cue governs the education mentions that follow it in the same sentence,
# until another cue appears. Held cues are listed so that "Étudiant(e) en
# Bac+3, titulaire d'un Bac+2" reads the Bac+2 as held. Only the participle
# "diplômé(e)" is a held cue: the noun in "vous préparez un diplôme Bac+5" is
# not (issue #63).
_HELD_CUE = re.compile(
    r"\b(?:titulaire|dipl[oô]m(?:é(?:\(e\)|e)?|e\(e\)|ee)s?|issue?(?:\(e\))?\s+d)",
    re.I,
)
# "actuellement en" only when a study level/programme follows — not
# "actuellement en recherche d'un stage".
_STUDY_WORD = (
    r"(?:bac|master|m\s*[12]\b|licence|l\s*[123]\b|bts|but|dut|[eé]cole|cycle|pr[eé]pa"
    r"|derni|premi|deuxi|troisi|quatri|cinqui|\d|formation|alternance|[eé]tudes?\b)"
)
_ENROLLED_CUE = re.compile(
    r"\b(?:[eé]tudiant(?:\(e\)|e|\.e)?s?\s+en|inscrit(?:\(e\)|e)?s?\s+en)\b"
    r"|\bactuellement\s+en\s+(?=" + _STUDY_WORD + r")",
    re.I,
)
# Separate pattern: "Étudiant(e) en dernière année d'…" shares its "en" with
# the cue above, and regex matches never overlap.
_ENROLLED_YEAR_CUE = re.compile(
    r"\b(?:en\s+)?(?:derni[eè]re|premi[eè]re|deuxi[eè]me|troisi[eè]me|quatri[eè]me|cinqui[eè]me|\d\s*(?:e|[eè]me))"
    r"\s+ann[eé]e\s+(?:de\b|du\b|des\b|d['’‘])",
    re.I,
)
_FINAL_YEAR_CUE = re.compile(r"\bderni[eè]re\s+ann[eé]e\b", re.I)
_PREPARING_CUE = re.compile(
    r"\b(?:vous\s+pr[eé]parez|tu\s+pr[eé]pares|en\s+cours\s+de\s+pr[eé]paration|pr[eé]parant)\b",
    re.I,
)
_CUE_LOOKBACK_CHARS = 100
_SENTENCE_SEPARATOR = re.compile(r"[.;!?\n]")

# Lowest Bac+N year a student can be in when enrolled in a programme named
# without a year. Programmes whose first year is not implied by their name
# (Licence, BTS, écoles d'ingénieur…) are absent: their stage is unknown.
_ENROLMENT_ENTRY_LEVEL = {
    "Master": 4, "MSc": 4, "MBA": 4, "Master 1": 4, "M1": 4,
    "Master 2": 5, "M2": 5, "Doctorat": 6, "PhD": 6,
}


def _governing_cue(text: str, match_start: int) -> tuple[EducationKind, re.Match[str] | None]:
    """The kind of the last held/enrolled/preparing cue before a mention,
    within its sentence. No cue → HELD (today's reading)."""
    lo = max(0, match_start - _CUE_LOOKBACK_CHARS)
    segment_start = lo
    for sep in _SENTENCE_SEPARATOR.finditer(text, lo, match_start):
        segment_start = sep.end()
    best: tuple[int, EducationKind, re.Match[str]] | None = None
    for kind, pattern in (
        (EducationKind.HELD, _HELD_CUE),
        (EducationKind.ENROLLED, _ENROLLED_CUE),
        (EducationKind.ENROLLED, _ENROLLED_YEAR_CUE),
        (EducationKind.PREPARING, _PREPARING_CUE),
    ):
        # No endpos: a cue's lookahead may need to see the mention itself.
        for cue in pattern.finditer(text, segment_start):
            if cue.start() >= match_start:
                break
            if best is None or cue.start() > best[0]:
                best = (cue.start(), kind, cue)
    if best is None:
        return EducationKind.HELD, None
    return best[1], best[2]


# "en cursus / cycle / formation Bac+5": the level names the programme, not
# the year the student is in.
_PROGRAMME_LEVEL_PREFIX = re.compile(
    r"\b(?:cursus|cycles?|formations?|fili[eè]res?|programmes?)\s+(?:de\s+(?:niveau\s+)?|niveau\s+)?$",
    re.I,
)


def _enrolment_level(
    cue: re.Match[str] | None, level: int, label: str, text: str = "", match_start: int = 0
) -> int | None:
    """Lowest Bac+N year implied by an enrolment mention, or None if unknown."""
    if cue is not None and _FINAL_YEAR_CUE.search(cue.group(0)):
        return level  # final year of the named programme
    if _PROGRAMME_LEVEL_PREFIX.search(text[max(0, match_start - 30):match_start]):
        return None
    if cue is not None and re.search(r"\d|premi|deuxi|troisi|quatri|cinqui", cue.group(0), re.I):
        return None  # "Ne année de …": year numbering is programme-specific
    if label.startswith("Bac+"):
        return level
    return _ENROLMENT_ENTRY_LEVEL.get(label)


# Programmes whose current year is not implied by their name. Named as an
# alternative in an enrolment requirement ("Étudiant(e) en école d'ingénieur
# ou en Master"), they make the required stage unknown — checked on the text
# itself because some spellings are not education mentions yet.
_UNKNOWN_STAGE_PROGRAMME = (
    r"(?:[eé]coles?|licence|bachelor|but\b|dut\b|bts\b|cycles?|pr[eé]pa)"
)
_UNKNOWN_STAGE_ALTERNATIVE = re.compile(
    r"^\s*(?:une?\s+|l['’‘]\s*)?" + _UNKNOWN_STAGE_PROGRAMME
    + r"|(?:\bou|,)\s+(?:en\s+|une?\s+|d['’‘]\s*une?\s+)?" + _UNKNOWN_STAGE_PROGRAMME,
    re.I,
)
# After a final-year cue only a NEW enrolment ("… ou en école d'ingénieur")
# is an alternative; "… ou de Master 2" stays inside the final-year scope.
_UNKNOWN_STAGE_AFTER_FINAL_YEAR = re.compile(
    r"(?:\bou|,)\s+en\s+" + _UNKNOWN_STAGE_PROGRAMME, re.I
)


def _enrolment_group_level(
    text: str, cue: re.Match[str] | None, group: list[EducationRequirement]
) -> int | None:
    """Lowest required year for mentions governed by one enrolment cue."""
    spans = [(r.span.start, r.span.end) for r in group if r.span is not None]
    members = [
        r for r in group
        if r.span is None or not any(
            (s, e) != (r.span.start, r.span.end) and s <= r.span.start and r.span.end <= e
            for s, e in spans
        )
    ]  # "Master 2" also matches the generic "Master" pattern: keep the longer one
    if cue is not None:
        end = len(text)
        separator = _SENTENCE_SEPARATOR.search(text, cue.end())
        if separator:
            end = separator.start()
        after_cue = text[cue.end():end]
        alternative = (
            _UNKNOWN_STAGE_AFTER_FINAL_YEAR if _FINAL_YEAR_CUE.search(cue.group(0))
            else _UNKNOWN_STAGE_ALTERNATIVE
        )
        if alternative.search(after_cue):
            return None
    # Unknown-stage programmes that are real alternatives were handled above;
    # otherwise they only qualify an explicit stage ("Bac+5 en école
    # d'ingénieur"), so the explicit stages decide.
    levels = [r.enrolment_level_min for r in members if r.enrolment_level_min is not None]
    return min(levels) if levels else None


# After a mention, a qualifier belongs to the degree only until a connector
# starts another requirement: "Bac+5 en informatique, avec une spécialité IA
# ou équivalent" — the "ou équivalent" qualifies the specialty (issue #40).
_REQUIREMENT_CONNECTOR = re.compile(
    r"\b(?:avec|ainsi\s+que|notamment|dont|et\s+(?:une?\b|des\b|de\s+la\b|du\b|d['’‘]))",
    re.I,
)


def _extract_importance(
    text: str,
    match_start: int,
    match_end: int,
    other_spans: list[tuple[int, int]] | None = None,
    experience_spans: list[tuple[int, int]] | None = None,
) -> tuple[Importance, bool, bool, bool]:
    """Determine importance and OR-alternative flags from context around an education match.

    Returns (importance, is_or_alternative, is_experience_alternative,
    is_desirable).

    Scans 120 characters before the match and 120 after for modifier keywords,
    clipped to the mention's own clause when ``other_spans`` (the other
    education mentions in *text*) places a neighbour across a clause separator
    — see _clause_bounds.

    Competing cues are resolved by distance to the mention, ties going to the
    reading that cannot reject (ADR 0004):

    - a non-eliminatory cue in the mention's sentence ("non éliminatoire",
      "not required") nearer than any mandatory cue → OPTIONAL;
    - a desirability cue ("souhaité", "un plus") nearer than any mandatory
      cue → PREFERRED with is_desirable (never a hard ceiling);
    - otherwise an equivalence clause ("ou équivalent") → PREFERRED stating
      the bar (is_desirable False), as before;
    - otherwise a mandatory cue → MANDATORY; no cue → UNKNOWN.

    "Bac+5 requis, anglais souhaité" therefore stays MANDATORY: the nearer
    cue qualifies the degree, the farther one the language.

    is_or_alternative is True when any OR-alternative phrase ("ou équivalent",
    "ou expérience équivalente", etc.) is detected — the candidate may satisfy
    either branch, so no score penalty should be applied for education mismatch
    (this does not affect hard-rejection — see EducationRequirement's docstring).

    is_experience_alternative is True only for the narrower "ou/sinon
    expérience équivalente" phrasing — an explicit, well-defined alternative
    (professional experience) distinct from a generic "ou équivalent" — and
    DOES exempt the requirement from the hard education ceiling.
    """
    left, right = _clause_bounds(
        text, match_start, match_end, other_spans or [], experience_spans
    )
    window_before = text[left:match_start]
    window_after = text[match_end:right]
    connector = _REQUIREMENT_CONNECTOR.search(window_after)
    if connector:
        window_after = window_after[:connector.start()]
    context = window_before + " " + window_after

    # Non-eliminatory cues count only inside the mention's sentence, but are
    # masked everywhere so "not required" never reads as "required".
    sentence_start = max(
        (m.end() for m in _SENTENCE_END.finditer(text, 0, match_start)), default=0
    )
    sentence_end_match = _SENTENCE_END.search(text, match_end)
    sentence_end = sentence_end_match.start() if sentence_end_match else len(text)
    negation_distance = _nearest_cue(
        _NON_ELIMINATORY_PATTERNS,
        window_before[max(0, sentence_start - left):],
        window_after[:max(0, sentence_end - match_end)],
    )
    masked_before = _mask(window_before, _NON_ELIMINATORY_PATTERNS)
    masked_after = _mask(window_after, _NON_ELIMINATORY_PATTERNS)
    mandatory_distance = _nearest_cue(_MANDATORY_PATTERNS, masked_before, masked_after)
    desirability_distance = _nearest_cue(_DESIRABILITY_PATTERNS, masked_before, masked_after)

    is_or_alt = any(p.search(context) for p in _OR_ALTERNATIVE_PATTERNS)
    is_experience_alt = any(p.search(context) for p in _EXPERIENCE_ALTERNATIVE_PATTERNS)

    def nearer_than_mandatory(distance: int | None) -> bool:
        return distance is not None and (
            mandatory_distance is None or distance <= mandatory_distance
        )

    if nearer_than_mandatory(negation_distance):
        return Importance.OPTIONAL, is_or_alt, is_experience_alt, False
    if nearer_than_mandatory(desirability_distance):
        return Importance.PREFERRED, is_or_alt, is_experience_alt, True
    if is_or_alt:
        return Importance.PREFERRED, is_or_alt, is_experience_alt, False
    if mandatory_distance is not None:
        return Importance.MANDATORY, False, False, False  # OR-alt doesn't soften mandatory
    # No qualifier found → UNKNOWN (ambiguous): never hard-rejects, no penalty.
    # Only hard-reject when an explicit mandatory word ("minimum", "requis", etc.) is present.
    return Importance.UNKNOWN, False, False, False


def _nearest_cue(patterns: list[re.Pattern[str]], before: str, after: str) -> int | None:
    """Distance in characters from the mention to the nearest cue, or None."""
    distances = [
        len(before) - m.end() for p in patterns for m in p.finditer(before)
    ] + [m.start() for p in patterns if (m := p.search(after))]
    return min(distances, default=None)


def _mask(window: str, patterns: list[re.Pattern[str]]) -> str:
    """Blank out *patterns* matches, keeping every other offset unchanged."""
    for p in patterns:
        window = p.sub(lambda m: " " * len(m.group(0)), window)
    return window


# In current postings "maîtrise" is overwhelmingly skill proficiency ("Maîtrise
# avancée de l'anglais", "Maîtrise Cloud", "C-Maîtrise professionnelle"); the
# Maîtrise degree was discontinued with the LMD reform. It therefore counts as
# an education mention only when a degree cue precedes it in the same sentence:
# "titulaire d'une maîtrise", "diplômé d'un bac et d'une maîtrise" (#51).
_DEGREE_CUE_REQUIRED = frozenset({"Maîtrise", "CAP", "BEP", "BUT"})
_DEGREE_CUE = re.compile(r"\b(?:titulaire|dipl[oô]m[eé]e?s?|dipl[oô]me)\b", re.I)
_DEGREE_CUE_LOOKBACK_CHARS = 60


def _has_degree_cue(text: str, match_start: int) -> bool:
    segment = text[max(0, match_start - _DEGREE_CUE_LOOKBACK_CHARS):match_start]
    separators = list(re.finditer(r"[.;!?\n]", segment))
    if separators:
        segment = segment[separators[-1].end():]
    return bool(_DEGREE_CUE.search(segment))


# Held education ranges (issue #58, owner decision 2026-09-18): two held
# mentions joined only by a range connector — "Bac+3 à Bac+5",
# "Bac+2/Bac+3", "Bac+3 ou Bac+4", "entre Bac+3 et Bac+5" — are ONE
# requirement whose minimum is the lower level, like enrolment ranges (#40).
# Mentions separated by anything else (a qualifier, a condition, a clause)
# stay separate requirements and keep the "highest explicit level" rule.
_RANGE_CONNECTOR = re.compile(r"\s*(?:à|a|au|/|-|–|—|ou)\s*", re.I)
_RANGE_ENTRE = re.compile(r"\bentre\s+(?:le\s+|un\s+)?$", re.I)
_IMPORTANCE_STRENGTH = {
    Importance.MANDATORY: 4, Importance.PREFERRED: 3, Importance.CORE: 2,
    Importance.OPTIONAL: 1, Importance.UNKNOWN: 0,
}


def _is_range_gap(text: str, lower: EducationRequirement, upper: EducationRequirement) -> bool:
    assert lower.span is not None and upper.span is not None
    between = text[lower.span.end:upper.span.start]
    if _RANGE_CONNECTOR.fullmatch(between):
        return True
    return (
        between.strip().lower() == "et"
        and bool(_RANGE_ENTRE.search(text[max(0, lower.span.start - 12):lower.span.start]))
    )


def _examples_of_range(
    text: str,
    upper: EducationRequirement,
    found: list[EducationRequirement],
    held: list[int],
    dropped: set[int],
) -> set[int]:
    """Mentions in the parenthesis that illustrates a range: "Bac à Bac+2 (BTS, DUT)".

    They name diplomas within the range, so they are not a separate, higher requirement
    (Phase B B5-G, from #189). Only mentions no higher than the range's top are taken; the
    parenthesis must open right after the range, within the same clause.
    """
    assert upper.span is not None
    opening = re.match(r"[^().;\n]{0,40}\(", text[upper.span.end:])
    if opening is None:
        return set()
    start = upper.span.end + opening.end()
    close = text.find(")", start)
    end = close if close != -1 else start + 80
    return {
        i for i in held
        if i not in dropped
        and (mention := found[i]).span is not None
        and start <= mention.span.start < end
        and mention.level_bac_plus <= upper.level_bac_plus
    }


def _merge_held_ranges(
    text: str, found: list[EducationRequirement], cues: list[re.Match[str] | None]
) -> None:
    """Collapse each adjacent held range into its lower mention, in place.

    The lower mention keeps its level, label and evidence span, and takes the
    strongest importance and alternative flags of the range, so "Bac+3 à
    Bac+5 requis" is a MANDATORY Bac+3 requirement. Chains ("Bac+2, Bac+3
    ou Bac+5") are not ranges: only a pair with nothing but a connector
    between them is merged.
    """
    held = [
        i for _start, i in sorted(
            (r.span.start, i) for i, r in enumerate(found)
            if r.kind == EducationKind.HELD and r.span is not None
        )
    ]
    dropped: set[int] = set()
    for a, b in zip(held, held[1:]):
        lower, upper = found[a], found[b]
        if a in dropped or lower.level_bac_plus >= upper.level_bac_plus:
            continue
        if not _is_range_gap(text, lower, upper):
            continue
        if _IMPORTANCE_STRENGTH[upper.importance] > _IMPORTANCE_STRENGTH[lower.importance]:
            lower.importance = upper.importance
            lower.is_desirable = upper.is_desirable
        elif upper.importance == lower.importance:
            lower.is_desirable = lower.is_desirable or upper.is_desirable
        lower.is_or_alternative = lower.is_or_alternative or upper.is_or_alternative
        lower.is_experience_alternative = (
            lower.is_experience_alternative or upper.is_experience_alternative
        )
        dropped.add(b)
        dropped.update(_examples_of_range(text, upper, found, held, set(dropped)))
    for i in sorted(dropped, reverse=True):
        del found[i]
        del cues[i]


# A diploma stated as the expected profile without a qualifier (owner decision 2026-12-22):
# the candidate is described as holding it ("De formation Bac+5", "Vous êtes diplômé d'un
# Master"), or it stands under a profile heading ("Profil recherché : Bac+5").
_HOLDING_CUE = re.compile(
    r"(?:(?<!centre )(?<!centres )(?<!organisme )(?<!programme )(?<!parcours )(?<!offre )"
    r"de\s+formation\b|dipl[oô]m[eé]|\bissue?\b|\btitulaire\b"
    r"|\b(?:vous\s+(?:avez|poss[eé]dez|disposez|justifiez)|tu\s+(?:as|poss[eè]des))\b)"
    r"[^.;!?\n•]{0,60}$", re.I)
_PROFILE_HEADING = re.compile(
    r"(?:profil(?:\s+(?:recherch[eé]|attendu|suivant))?|qualifications?|pr[eé]-?requis)"
    r"[\s*_#]*(?:[:!?>\n→-]|$)", re.I)
_PROFILE_HEADING_CHARS = 120
# The sentence talks about other people, or about a diploma still being prepared.
_NOT_HELD_BY_CANDIDATE = re.compile(
    r"[eé]quipe|encadr|[eé]tudiant|alternant|apprenti|pr[eé]par|\bnos\b|\bnotre\b", re.I)
# Another way in than the diploma, or a list of accepted situations.
_OTHER_WAY_IN = re.compile(
    r"\b(?:ou|sinon|or)\s+(?:"
    r"(?:(?:disposant|justifiant|b[eé]n[eé]ficiant)\s+)?(?:(?:une?|d['’]une|votre|par)\s+)?"
    r"(?:(?:solide|premi[eè]re|longue|forte|bonne|equivalent)\s+)?exp[eé]rience"
    r"|(?:(?:plus\s+de|au\s+moins)\s+)?\w+\s+(?:ans|ann[eé]es)\s+d['’]?\s?exp[eé]rience"
    r"|(?:vous\s+avez\s+)?(?:un\s+)?parcours\s+[eé]quivalent"
    r"|[^.,;!?\n•]{0,30}\bacquis[^.,;!?\n•]{0,15}\bexp[eé]rience)"
    r"|autodidacte|\ben\s+cours\b", re.I)


def _is_stated_profile(text: str, start: int, end: int) -> bool:
    """True when the unqualified mention at ``start:end`` describes the expected candidate."""
    sentence_start = max((m.end() for m in _SENTENCE_END.finditer(text, 0, start)), default=0)
    sentence_end = _SENTENCE_END.search(text, end)
    before = text[sentence_start:start]
    after = text[end:sentence_end.start() if sentence_end else len(text)]
    if _NOT_HELD_BY_CANDIDATE.search(before) or _OTHER_WAY_IN.search(before + " " + after):
        return False
    return bool(
        _HOLDING_CUE.search(before)
        or _PROFILE_HEADING.search(text[max(0, start - _PROFILE_HEADING_CHARS):start])
    )


def _stated_profile_level(text: str, found: list[EducationRequirement]) -> int | None:
    """The lowest held level mentioned, when at least one is stated as the expected profile.

    The lowest, not the stated one: a posting that also names a lower diploma may accept it,
    and a doubt never rejects.
    """
    held = [r for r in found if r.kind == EducationKind.HELD and r.span is not None]
    if not any(
        r.importance == Importance.UNKNOWN and r.span is not None
        and _is_stated_profile(text, r.span.start, r.span.end)
        for r in held
    ):
        return None
    return min(r.level_bac_plus for r in held)


def extract_education(text: str) -> EducationRequirement | None:
    """Extract the highest explicitly stated education requirement from *text*.

    Returns None when no education requirement is found.

    When multiple education levels are mentioned:
    - an adjacent held range ("Bac+3 à Bac+5", "BTS ou Licence") is one
      requirement at its LOWEST level (#58);
    - otherwise held requirements win over enrolment/preparing ones, and among
      them the HIGHEST mandatory level, then highest preferred, then highest
      core ("Bac+2 souhaité, Bac+5 exigé" → Bac+5);
    - enrolment mentions governed by one cue form a range starting at its
      lowest level (#40).
    """
    if not text:
        return None

    found: list[EducationRequirement] = []
    cues: list[re.Match[str] | None] = []

    matches = [
        (m, level, label)
        for pattern, level, label in _EDUCATION_PATTERNS
        for m in pattern.finditer(text)
    ]
    spans = [(m.start(), m.end()) for m, _level, _label in matches]
    # Experience durations bound the context like neighbouring education
    # mentions do, but are not education mentions themselves (issue #41).
    experience_spans = [
        (e.start(), e.end()) for e in _EXPERIENCE_DURATION.finditer(text)
        if not any(s < e.end() and e.start() < t for s, t in spans)
    ]

    for m, level, label in matches:
        if label in _DEGREE_CUE_REQUIRED and not _has_degree_cue(text, m.start()):
            continue
        # Mentions overlapping this one (e.g. two patterns matching the same
        # words) are the same mention, not a neighbour.
        others = [
            (start, end) for start, end in spans if end <= m.start() or start >= m.end()
        ]
        importance, is_or_alt, is_experience_alt, is_desirable = _extract_importance(
            text, m.start(), m.end(), others, experience_spans
        )
        raw_snippet = text[max(0, m.start() - 30): m.end() + 30].strip()
        span = EvidenceSpan(
            text=raw_snippet,
            start=m.start(),
            end=m.end(),
            field="description",
            extractor_id=f"education.{label.lower().replace('+', 'p').replace(' ', '_')}.v1",
        )
        kind, cue = _governing_cue(text, m.start())
        found.append(EducationRequirement(
            level_bac_plus=level,
            level_label=label,
            importance=importance,
            is_or_alternative=is_or_alt,
            is_experience_alternative=is_experience_alt,
            is_desirable=is_desirable,
            raw_text=raw_snippet,
            span=span,
            kind=kind,
            enrolment_level_min=(
                _enrolment_level(cue, level, label, text, m.start())
                if kind == EducationKind.ENROLLED else None
            ),
        ))
        cues.append(cue)

    if not found:
        return None

    _merge_held_ranges(text, found, cues)

    stated_level = _stated_profile_level(text, found)
    for r in found:
        if r.kind == EducationKind.HELD:
            r.stated_profile_level = stated_level

    # Held requirements with an explicit qualifier win, enforceable ones
    # first: 1. the HIGHEST mandatory level, 2. highest preferred stating the
    # bar ("Bac+3 ou équivalent"), 3. highest desirable preferred ("Bac+5
    # apprécié"), 4. highest core. A wish never hides a requirement.
    held = [r for r in found if r.kind == EducationKind.HELD]
    for importance, desirable in (
        (Importance.MANDATORY, False),
        (Importance.PREFERRED, False),
        (Importance.PREFERRED, True),
        (Importance.CORE, False),
    ):
        candidates = [
            r for r in held if r.importance == importance and r.is_desirable == desirable
        ]
        if candidates:
            return max(candidates, key=lambda r: r.level_bac_plus)

    # Preparing a diploma that is explicitly made mandatory is judged like a
    # held requirement by the gate ("Vous préparez un Bac+5 minimum").
    preparing_mandatory = [
        r for r in found
        if r.kind == EducationKind.PREPARING and r.importance == Importance.MANDATORY
    ]
    if preparing_mandatory:
        return max(preparing_mandatory, key=lambda r: r.level_bac_plus)

    # Enrolment: mentions governed by the same cue form one range, which
    # starts at its lowest level ("Étudiant(e) en Bac+3 à Bac+4" → Bac+3).
    # A member of unknown stage makes the whole group unknown (conservative).
    enrolled_groups: dict[int, tuple[re.Match[str] | None, list[EducationRequirement]]] = {}
    for requirement, cue in zip(found, cues):
        if requirement.kind == EducationKind.ENROLLED:
            key = cue.start() if cue is not None else -1
            enrolled_groups.setdefault(key, (cue, []))[1].append(requirement)
    if enrolled_groups:
        group_cue, group = next(iter(enrolled_groups.values()))
        representative = max(group, key=lambda r: r.level_bac_plus)
        representative.enrolment_level_min = _enrolment_group_level(text, group_cue, group)
        return representative

    preparing = [r for r in found if r.kind == EducationKind.PREPARING]
    if preparing:
        return max(preparing, key=lambda r: r.level_bac_plus)

    return max(found, key=lambda r: r.level_bac_plus)


def candidate_education(profile: object) -> tuple[int | None, str | None, int | None]:
    """``(max Bac+N, display label, held Bac+N)`` the requirements gate compares offers against.

    Profile v2 (F5.3): the highest held French/EQF level, as the highest Bac+N that level
    covers (offers are compared by level), labelled "level 6 (BUT)"; ``held Bac+N`` is the
    lowest Bac+N of that level (the real one for every named qualification: BUT/Licence 3,
    Master 5), used where years of study matter (enrolment). No held qualification: no
    education constraint (the v1 field is hidden in a v2 profile, so it is not used).
    A v1 profile: ``max_education`` for both (no label: the gate words it as Bac+N).
    """
    from src.models.levels import level_to_max_bac_plus, level_to_min_bac_plus

    if int(getattr(profile, "profile_version", 1) or 1) >= 2:
        held = [e for e in (getattr(profile, "education", None) or [])
                if getattr(e, "level", None) is not None and not getattr(e, "in_progress", False)]
        if not held:
            return None, None, None
        top = max(held, key=lambda e: e.level)
        name = (top.qualification or "").strip()
        label = f"level {top.level}" + (f" ({name})" if name else "")
        return level_to_max_bac_plus(top.level), label, level_to_min_bac_plus(top.level)
    raw = getattr(profile, "max_education", None)
    level = parse_education_level(raw) if raw else None
    return level, None, level


def candidate_education_in_progress(profile: object) -> tuple[int | None, str | None]:
    """``(max Bac+N, display label)`` of the highest qualification being prepared, when it
    is above every held one; ``(None, None)`` otherwise.

    Preparing a level is not holding it, and it is not evidence of falling short of it
    either: the gate lets an offer asking that level through with the doubt recorded
    instead of rejecting it. A v1 profile has no in-progress entry.
    """
    from src.models.levels import level_to_max_bac_plus

    if int(getattr(profile, "profile_version", 1) or 1) < 2:
        return None, None
    entries = [e for e in (getattr(profile, "education", None) or [])
               if getattr(e, "level", None) is not None]
    preparing = [e for e in entries if getattr(e, "in_progress", False)]
    if not preparing:
        return None, None
    top = max(preparing, key=lambda e: e.level)
    held = [e.level for e in entries if not getattr(e, "in_progress", False)]
    if held and max(held) >= top.level:
        return None, None
    name = (top.qualification or "").strip()
    label = f"level {top.level}" + (f" ({name})" if name else "")
    return level_to_max_bac_plus(top.level), label
