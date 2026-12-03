"""Build the golden file that pins the requirements gate's technology word-list results.

``tests/test_technology_vocabulary_equivalence.py`` compares today's results with this file. It was
first generated while the word list still lived in ``src/requirements/principal_skill.py`` and must
keep passing, byte for byte, after the list moved to ``config/presets/it.yaml`` (#266).

Regenerate only together with an owner-approved change of the word list in
``config/presets/it.yaml``; the diff of ``golden.json`` is then part of the review. The output must
not depend on the hash seed — check it first (from the repository root):

    for s in 0 1 2; do PYTHONHASHSEED=$s python scripts/build_technology_vocabulary_golden.py --out /tmp/golden-$s.json; done
    cmp /tmp/golden-0.json /tmp/golden-1.json && cmp /tmp/golden-0.json /tmp/golden-2.json
    python scripts/build_technology_vocabulary_golden.py --out tests/fixtures/technology_vocabulary/golden.json

Only call forms that exist both before and after the move are used.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.models.job import Job  # noqa: E402
from src.requirements.extractor import RequirementExtractor  # noqa: E402
from src.requirements.llm_corroboration import evaluate_llm_tech_claim  # noqa: E402
from src.requirements.principal_skill import (  # noqa: E402
    _norm,
    _normalize_user_skills,
    detect_missing_principal_skills_with_or,
    extract_known_technologies,
    is_skill_label,
)

DATASETS = ROOT / "tests" / "fixtures" / "evaluation" / "datasets"
DEFAULT_OUT = ROOT / "tests" / "fixtures" / "technology_vocabulary" / "golden.json"

GENERIC_SKILL_SETS: list[list[str]] = [
    [],
    ["python", "javascript"],
    ["java"],
    ["php"],
    ["c#", ".net"],
    ["ruby"],
    ["node.js", "vue.js", "typescript"],
]

EDGE_TITLES: list[str] = [
    "Développeur R", "R Developer", "Python/R analyst", "R / Python", "Ingénieur R&D",
    "Développeur.net", "Xdeveloppeur.net", "Lead .NET Core", "ASP.NET developer",
    "Développer en Java", "Développeuse Kotlin", "Programmeuse Scala", "Tech Lead Java / React",
    "Java / Spring Boot", "Spring Boot Developer", "Flutter dev", "Rails engineer",
    "C/C++ ingénieure", "Responsable Go-to-Market", "Golang dev", "Consultant SAP",
    "Chef de projet SAP", "PHP ou Java développeur", "Java or Python developer",
    "Développeur Node.js / Vue.js", "Développeur C#", "dot net developer", ".NET Framework expert",
    "Spécialiste Cobol", "Technicienne Assembly", "Ingénieur R", "R ingénieur", "Développeur R&D Java",
    "Architecte .NET", "Commercial planet.net", "Expert.net", "Developpeus Rust", "Lead Dev Go",
    "Team Leader Java", "Data engineer Scala / Spark", "Ingénieur Ruby on Rails", "Développeur iOS Swift",
    "Développeur Android Kotlin", "Programmeur VBA Excel", "Ingénieur Fortran / C++",
]

NEGATIVE_PROBES: list[str] = [
    "comptabilite", "soins infirmiers", "cuisine", "vente", "logistique", "excel", "management",
    "anglais", "communication", "autonomie", "rigueur", "boulangerie", "caces", "pharmacologie",
    "permis b", "accueil", "negociation", "hygiene", "inventaire", "facturation",
    "js", "node", "nodejs", "developpeur", "engineer", "lead",
]

CLAIMS = ["js", "django", "vue", "spring", "flutter", "rust"]
CLAIM_PROFILES: list[list[str]] = [["javascript"], ["python"], ["java"]]


def _load_jobs() -> tuple[list[dict[str, str]], dict[str, list[str]]]:
    """Distinct jobs of every dataset (sorted glob) and each G-MO-T profile's skills."""
    import yaml

    jobs: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    profiles: dict[str, list[str]] = {}
    for path in sorted(DATASETS.glob("*/jobs.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            raw = json.loads(line)
            key = (str(raw.get("title") or ""), str(raw.get("description") or ""))
            if key in seen:
                continue
            seen.add(key)
            jobs.append({"title": key[0], "description": key[1], "group": path.parent.name})
        profile_path = path.parent / "profile.yaml"
        if path.parent.name.startswith("g-mo-t-") and profile_path.is_file():
            data = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
            profiles[path.parent.name] = [str(s) for s in data.get("target_skills") or []]
    return jobs, profiles


def _skill_results(extractor: RequirementExtractor, idx: int, title: str, description: str) -> dict:
    req = extractor._extract_heuristic(Job(id=f"case-{idx}", title=title, description=description, source="golden"))
    return {
        "principal": list(req.principal_skill_mismatches),
        "or": list(req.title_or_alternatives),
        "skills": [[s.skill, s.importance.value, bool(s.is_principal)] for s in req.skills],
    }


def build() -> dict:
    jobs, profiles = _load_jobs()
    cases = jobs + [{"title": t, "description": "", "group": "edge"} for t in EDGE_TITLES]
    skill_sets = [list(s) for s in GENERIC_SKILL_SETS] + [profiles[k] for k in sorted(profiles)]
    gmot_sets = {len(GENERIC_SKILL_SETS) + i for i in range(len(profiles))}

    results: list[list] = []  # [case, skill_set, title_hard, title_or, heuristic]
    for si, skills in enumerate(skill_sets):
        extractor = RequirementExtractor(user_skills=list(skills), technology_gate=True)
        for ci, case in enumerate(cases):
            if si in gmot_sets and not case["group"].startswith("g-mo-t-"):
                continue
            hard, ors = detect_missing_principal_skills_with_or(case["title"], list(skills))
            heur = _skill_results(extractor, ci, case["title"], case["description"])
            if hard or ors or heur["principal"] or heur["or"] or heur["skills"]:
                results.append([ci, si, hard, ors, heur])

    free_text = []
    for ci, case in enumerate(cases):
        tags = extract_known_technologies(f"{case['title']} {case['description']}")
        if tags:
            free_text.append([ci, tags])

    try:  # before the move (#266 AC2)
        from src.requirements.principal_skill import KNOWN_TECHNOLOGIES as known  # type: ignore[attr-defined]
    except ImportError:  # after the move: the app's preset vocabulary
        from src.discovery.presets import app_technology_vocabulary

        known = app_technology_vocabulary().known_technologies
    known_sorted = sorted(known)
    assert all(is_skill_label(w, technologies_only=True) for w in known_sorted)
    assert not any(is_skill_label(w, technologies_only=True) for w in NEGATIVE_PROBES)

    claims = []
    for skills in CLAIM_PROFILES:
        user_norm = _normalize_user_skills(skills)
        for claim in CLAIMS:
            text = f"Poste de developpeur. Competences : {claim} requis."
            verdict = evaluate_llm_tech_claim(
                claim, target_domains=[], user_skills_norm=user_norm, corroboration_text=text,
                corroboration_text_norm=_norm(text), extractor_id="golden",
            )
            claims.append([skills, claim, verdict.outcome])

    return {
        "cases": [{"title": c["title"], "description": c["description"]} for c in cases],
        "skill_sets": skill_sets,
        "gmot_skill_sets": sorted(gmot_sets),
        "gmot_cases": [i for i, c in enumerate(cases) if c["group"].startswith("g-mo-t-")],
        "results": results,
        "free_text": free_text,
        "known_technologies": known_sorted,
        "negative_probes": NEGATIVE_PROBES,
        "claims": claims,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(build(), ensure_ascii=False, sort_keys=True, indent=0)
    args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
