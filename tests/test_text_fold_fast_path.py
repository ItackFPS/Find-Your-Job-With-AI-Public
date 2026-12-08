"""The ASCII fast path and the cache of the text folds give exactly the full fold's result."""

from __future__ import annotations

import unicodedata

import pytest

from src.pipeline import filter as flt
from src.pipeline import scoring
from src.requirements import vocabulary


def _full_fold(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").lower()


SAMPLES = ["", "Python", "DÉVELOPPEUR Full-Stack", "Ingénieur(e) données – Lyon", "ÇA VA", "ﬁnance",
           "naïve café " * 40, "Straße", "ŒUVRE", "x" * 300 + "é", "j'ai", "C++ / C#"]


@pytest.mark.parametrize("text", SAMPLES)
def test_every_fold_matches_the_full_fold(text: str) -> None:
    expected = _full_fold(text)
    assert scoring._norm_text(text) == expected
    assert scoring._norm_text(text) == expected        # again: from the cache
    assert flt._normalize(text) == expected
    assert vocabulary._norm(text) == expected


@pytest.mark.parametrize("term,text,hit", [
    ("git", "we use git daily", True), ("git", "digit", False), ("ai", "aide", False),
    ("c++", "c++ developer", True), ("lead", "leadership", False),
])
def test_word_patterns_keep_their_boundaries(term: str, text: str, hit: bool) -> None:
    assert (scoring._word_pattern(term).search(text) is not None) is hit
    assert (flt._word_pattern(term).search(text) is not None) is hit
    assert flt._build_description_pattern([term]) is flt._build_description_pattern([term])  # compiled once
