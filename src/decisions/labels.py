"""French labels for the codes that decision texts show to the user (#341: French-only app).

Shared by the decision journal (evidence messages) and the offer page explanation, so both name a
check, a score factor or a pipeline stage the same way. Unknown codes are shown as they are.
"""

from __future__ import annotations

FILTER_LABELS = {
    "location": "lieu", "posting_language": "langue de l’offre (français)",
    "distance": "distance du domicile (stricte)", "remote_policy": "zone du télétravail",
    "remote": "politique de télétravail", "work_mode": "mode de travail", "seniority": "niveau",
    "published_age": "ancienneté de l’offre", "salary": "salaire",
    "title_keywords": "mots-clés du poste ou du domaine", "contract_type": "type de contrat",
}
FACTOR_LABELS = {
    "location_fit": "Adéquation du lieu", "domain_relevance": "Pertinence du domaine",
    "skills_match": "Compétences", "seniority_match": "Adéquation du niveau",
    "experience_fit": "Adéquation de l’expérience",
}
STAGE_LABELS = {
    "validate": "validation", "deduplicate": "dédoublonnage", "filter": "filtre strict",
    "requirements_gate": "contrôle des exigences", "llm_eligibility": "contrôle d’éligibilité (IA)",
    "score": "notation", "ranking": "classement",
}
OUTCOME_LABELS = {"accepted": "Retenue", "rejected": "Écartée", "review": "À vérifier"}
DIMENSION_LABELS = {
    "education": "diplôme", "experience": "expérience", "skills": "compétences", "skill": "compétences",
    "seniority": "niveau", "language": "langue",
}
STATE_LABELS = {"satisfied": "respectée", "violated": "non respectée", "unknown": "inconnue"}


def of(label: str) -> str:
    """French "de" before a label, elided before a vowel: "de diplôme", "d’expérience"."""
    return f"d’{label}" if label[:1].lower() in "aeéèêiouy" else f"de {label}"


def filter_label(code: str) -> str:
    return FILTER_LABELS.get(code, code)


def factor_label(code: str) -> str:
    return FACTOR_LABELS.get(code, code)


def stage_label(code: str) -> str:
    return STAGE_LABELS.get(code, code)
