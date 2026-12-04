"""Free-text skill tags skip ordinary words (issue #337).

Offers without structured skills get tags guessed from their title and description
(``extract_known_technologies``). A technology listed in ``free_text_excluded`` is never tagged
that way; one listed in ``free_text_context`` is tagged only when one of its qualifiers is in the
same text.
"""

from __future__ import annotations

import pytest

from src.requirements.principal_skill import extract_known_technologies
from src.requirements.vocabulary import merge, parse_technologies


def _vocab(**extra):
    raw = {"languages": {"java": ["java"]}, "platforms": ["shell", "bash", "linux"], **extra}
    vocab = parse_technologies(raw)
    assert vocab is not None
    return vocab


# -- parsing and merging (inline vocabularies) ---------------------------------------------------

def test_free_text_context_is_parsed_tolerantly() -> None:
    vocab = _vocab(free_text_context={"Shell": ["BASH", "Écho"], "helm": "kubernetes", "x": [], "y": 3})
    assert vocab.free_text_context == (("shell", ("bash", "echo")), ("helm", ("kubernetes",)))
    assert _vocab(free_text_context=["shell", "bash"]).free_text_context == ()
    assert _vocab().free_text_context == ()


def test_absent_context_key_keeps_todays_tagging() -> None:
    assert extract_known_technologies("Station Shell", _vocab()) == ["shell"]


def test_empty_qualifier_list_keeps_todays_tagging() -> None:
    assert extract_known_technologies("Station Shell", _vocab(free_text_context={"shell": []})) == ["shell"]


def test_context_gates_a_word_until_a_qualifier_appears() -> None:
    vocab = _vocab(free_text_context={"shell": ["bash", "script"]})
    assert extract_known_technologies("Station Shell", vocab) == []
    assert extract_known_technologies("Shell et bash", vocab) == ["bash", "shell"]
    assert extract_known_technologies("Shell, scripts : non", vocab) == []        # whole words only
    assert extract_known_technologies("Station Shell, description du poste", vocab) == []
    assert extract_known_technologies("Shell bashful", vocab) == []


def test_excluded_wins_over_context() -> None:
    vocab = _vocab(free_text_context={"shell": ["bash"]}, free_text_excluded=["shell"])
    assert extract_known_technologies("Shell et bash", vocab) == ["bash"]


def test_merge_unions_qualifiers_and_keeps_a_gate() -> None:
    a = _vocab(free_text_context={"shell": ["bash"]})
    b = _vocab(free_text_context={"shell": ["linux"]})
    c = _vocab()
    kept = merge([a, c])
    assert kept.free_text_context == (("shell", ("bash",)),)
    assert extract_known_technologies("Station Shell", kept) == []
    both = merge([a, b])
    assert both.free_text_context == (("shell", ("bash", "linux")),)
    assert extract_known_technologies("Shell sous Linux", both) == ["linux", "shell"]
    assert extract_known_technologies("Shell et bash", both) == ["bash", "shell"]


# -- the app's (IT preset) list ------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "écho doppler",
    "fiber to the home",
    "Station Shell",
    "livreur Express",
    "play time, temps de rest",
    "Spring menu, next week",
    "Helm, Rails de guidage",
    "Gin tonic et tokio hotel",
    "TS ligne 5, Electron libre, assembly générale, Groovy party, Jakarta",
    "Spark plug mécanicien",
    "Play a key role in our framework",
    "Station Shell, description du poste",
])
def test_ordinary_words_are_not_tagged(text: str) -> None:
    assert extract_known_technologies(text) == []


def test_api_and_cloud_stay_as_today() -> None:
    assert extract_known_technologies("cloud et API") == ["api", "cloud"]


@pytest.mark.parametrize(("text", "expected"), [
    ("Développeur Java Spring Boot", ["java", "spring", "spring boot"]),
    ("Node.js / Express.js", ["express", "express.js", "node.js"]),
    ("Développeur Node / Express", ["express"]),
    ("shell scripting et bash", ["bash", "shell"]),
    ("Expérience Linux et shell", ["linux", "shell"]),
    ("API REST", ["api", "rest"]),
    ("Helm charts sur Kubernetes", ["helm", "kubernetes"]),
    ("Ruby on Rails", ["rails", "ruby", "ruby on rails"]),
    ("Développeur Ruby / Rails", ["rails", "ruby"]),
    ("Scala Play Framework", ["play", "scala"]),
    ("Data engineer Scala / Spark", ["scala", "spark"]),
    ("PySpark et Spark", ["spark"]),
    ("Spark en environnement big-data", ["spark"]),
    ("Spring Framework", ["spring"]),
    ("Kotlin + Spring", ["kotlin", "spring"]),
])
def test_it_context_keeps_the_tags(text: str, expected: list[str]) -> None:
    assert extract_known_technologies(text) == expected


def test_excluded_words_keep_their_multiword_forms() -> None:
    assert extract_known_technologies("Next.js et React") == ["next.js", "react"]
    assert extract_known_technologies("Développeur TypeScript") == ["typescript"]
