"""A diploma stated as the expected profile rejects without "exigé" (owner decision 2026-12-22)."""

from __future__ import annotations

import pytest

from src.requirements.education import extract_education
from src.requirements.gate import HardConstraintGate
from src.requirements.models import ConstraintState, JobRequirements


def _check(text: str, **kw):
    """A candidate who holds the Bac and prepares a BTS (Bac+2), like the owner's case."""
    gate = HardConstraintGate(user_max_education_level=0, user_in_progress_education_level=2, **kw)
    return gate.check(JobRequirements(education=extract_education(text)))


@pytest.mark.parametrize("text", [
    "De formation Bac+5 en informatique, vous aimez Linux.",
    "Vous êtes diplômé(e) d'une École d'ingénieur ou d'un Master et possédez une première expérience.",
    "Vous avez un Bac+5 en cybersécurité.",
    "De formation Bac+5 (école d'ingénieur ou université), vous justifiez de 5 ans d'expérience.",
    "Profil recherché :\n- Bac+5 en cybersécurité, sécurité informatique",
    "Votre profil\n\n* Un Master avec une spécialisation en cloud",
    "De formation Bac+3 à Bac+5 en informatique.",
    "De formation Bac+5. Un doctorat est un plus.",
])
def test_a_level_stated_as_the_expected_profile_rejects(text: str) -> None:
    result = _check(text)
    assert not result.passes
    assert [r.type for r in result.reasons] == ["education"]
    assert "expected profile" in result.reasons[0].message


@pytest.mark.parametrize("text", [
    "Vous avez un Bac+5 ou une expérience équivalente.",
    "De formation Bac+5 ou expérience équivalente.",
    "De formation Bac+5, ou autodidacte passionné.",
    "De formation Bac+5 ou 5 ans d'expérience dans le domaine.",
    "Diplômé d'un Bac+3 en informatique, ou plus de cinq années d'expérience professionnelle.",
    "De formation supérieure (Bac+3 à Bac+5) ou disposant d’une expérience équivalente.",
    "Diplômé d'un Bac+5 ou niveau équivalent acquis par l'expérience.",
    "Vous avez un diplôme (Bac+5), ou vous avez un parcours équivalent.",
    "Profil recherché : Bac+5 souhaité.",
    "Votre profil : Bac+2, idéalement Bac+5.",
    "De formation Bac+2 à Bac+5 en informatique.",
    "De formation Bac+2 en informatique.",
    "Profil recherché : BAC + 3 validé, BAC + 5 validé ou en cours.",
    "Vous rejoignez une équipe d'ingénieurs diplômés d'un Bac+5.",
    "Le centre de formation Bac+5 recrute.",
    "Vous préparez un Bac+5 en informatique.",
    "Votre profil : préparation d'un Bac+5 dans le développement logiciel.",
    "Bac+5 en informatique.",
])
def test_a_wish_an_alternative_or_a_lower_accepted_level_never_rejects(text: str) -> None:
    assert _check(text).passes


def test_the_rule_follows_the_profile_ceiling_and_switch() -> None:
    text = "De formation Bac+5 en informatique."
    edu = JobRequirements(education=extract_education(text))
    assert HardConstraintGate(user_max_education_level=5).check(edu).states["education"] == ConstraintState.SATISFIED
    assert _check(text, education_hard_constraint=False).passes
