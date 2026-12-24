"""What an offer's words say about the experience it wants, when it states no number of years.

Read by the score only (``scoring._score_level_fit``, ADR 0041): it ranks, it never rejects.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

# "Débutant(e)", "débutant(e)s", "débutant·e·s", "diplômé.e": read as the plain word.
_INCLUSIVE = re.compile(r"(?<=[a-z])(?:[(/.\u00b7-](?:e|ne)s?\)?(?:[.\u00b7-]?s)?|\(s\))(?![a-z])")

# Wordings that cancel or invert a phrase below; removed before the search.
_CANCELLED = re.compile(
    r"(?:pas de |non[- ])debutante?s?"
    r"|(?:debutante?s?|jeunes? diplomee?s?) (?:non acceptee?s?|refusee?s?|s'abstenir)"
    r"|junior[- ]entreprise"
    r"|(?:sans|aucune|pas d')\s?experience (?:significative|confirmee|solide|averee)")
_ENTRY = re.compile(
    r"\bdebutant|\bjeunes? diplome|\bjunior\b|\bpremiere experience|\bsortie d'ecole|\b(?:sans|aucune) experience")
_EXPERIENCED = re.compile(
    r"\bexperience (?:professionnelle )?(?:\w+ )?(?:significative|confirmee|solide|averee|reussie)"
    r"|\bsolides? experiences?|\b(?:profil|professionnel) (?:confirme|experimente|senior)"
    r"|\bexpertise (?:confirmee|solide|averee)")


def _plain(text: str) -> str:
    """Lower case, no accents or inclusive endings, straight apostrophes, single spaces."""
    nfd = unicodedata.normalize("NFD", text.replace("\u2019", "'"))
    bare = "".join(c for c in nfd if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", _INCLUSIVE.sub("", bare))


def wording_level(title: str | None, description: str | None) -> Literal["entry", "experienced"] | None:
    """``entry`` ("débutant accepté"), ``experienced`` ("expérience significative"), or None when the
    offer says neither, or both."""
    text = _CANCELLED.sub(" ", _plain(f"{title or ''}\n{description or ''}"))
    entry, experienced = _ENTRY.search(text) is not None, _EXPERIENCED.search(text) is not None
    if entry == experienced:
        return None
    return "entry" if entry else "experienced"
