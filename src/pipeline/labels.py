"""French labels for the check codes the offer page explanation shows (#341: French-only app).

Unknown codes are shown as they are.
"""

from __future__ import annotations

FILTER_LABELS = {
    "location": "lieu", "posting_language": "langue de l’offre (français)",
    "distance": "distance du domicile (stricte)", "remote_policy": "zone du télétravail",
    "remote": "politique de télétravail", "work_mode": "mode de travail", "seniority": "niveau",
    "published_age": "ancienneté de l’offre", "salary": "salaire",
    "title_keywords": "mots-clés du poste ou du domaine", "contract_type": "type de contrat",
}


def filter_label(code: str) -> str:
    return FILTER_LABELS.get(code, code)
