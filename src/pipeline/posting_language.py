"""Which language an offer is written in: French, English, both, or too short to tell (#341).

The app targets offers written in French. The rule counts French and English function words
(grammar, not vocabulary) in the title and the start of the description: English wins only when
its words clearly outnumber the French ones, so a bilingual offer, or a French offer full of
English technical terms, stays French.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

PostingLanguage = Literal["fr", "en", "mixed"]

# Words that belong to one language only once accents are removed ("a", "en", "on", "or" are
# both French and English and are left out).
_FRENCH = frozenset(
    "le la les des du de et est un une pour dans avec sur vous nous votre vos au aux qui que ou "
    "ce cette ces sont par plus etre sera notre nos poste entreprise ses son sa".split()
)
_ENGLISH = frozenset(
    "the and is are you we our your for with to of in this will be as at by from that who "
    "have has role team".split()
)
_WORDS_READ = 400        # the start of the text is enough and keeps the check cheap
_MIN_FUNCTION_WORDS = 8  # fewer than this: too short to tell
_DOMINANCE = 1.5         # one language's words must outnumber the other's by this factor


def _words(text: str) -> list[str]:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z]+", ascii_text)[:_WORDS_READ]


def function_word_counts(title: str | None, description: str | None) -> tuple[int, int]:
    """(French, English) function words in the title and the start of the description."""
    words = _words(f"{title or ''} {description or ''}")
    return sum(w in _FRENCH for w in words), sum(w in _ENGLISH for w in words)


def detect_posting_language(title: str | None, description: str | None) -> PostingLanguage | None:
    """``"fr"``, ``"en"``, ``"mixed"`` (both languages), or None when the text is too short."""
    french, english = function_word_counts(title, description)
    if french + english < _MIN_FUNCTION_WORDS:
        return None
    if english > _DOMINANCE * french:
        return "en"
    if french > _DOMINANCE * english:
        return "fr"
    return "mixed"
