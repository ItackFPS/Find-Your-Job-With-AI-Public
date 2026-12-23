"""Distance + remote-policy location matching (F4.3): filter, scoring, evidence, FT départements."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.geo.places import resolve_place
from src.models.job import Job
from src.models.profile import JobSearchProfile
from src.pipeline import location_distance as ld
from src.pipeline.filter import build_filter_config, explain_filter_checks, filter_jobs, load_filters
from src.pipeline.scoring import (
    build_scoring_config,
    load_scoring_config,
    score_jobs_with_breakdown,
)

ROOT = Path(__file__).resolve().parents[1]
TOULON = {"name": "Toulon", "insee": "83137", "lat": 43.1361, "lon": 5.9334, "department": "83",
          "precision": "commune"}


def _profile(**geo) -> JobSearchProfile:
    geography = {"preferred_countries": ["France"], "home": TOULON, "max_distance_km": 60, **geo}
    return JobSearchProfile(target_domains=["software_development"], target_skills=["python"],
                            geography=geography)


def _cfg(**geo) -> dict:
    cfg = ld.distance_config(_profile(**geo))
    assert cfg is not None
    return cfg


def _job(jid="j", **kw) -> Job:
    kw.setdefault("title", "Développeur Python")
    return Job(id=jid, source="test", **kw)


# The v1 #1-ranked false positive (plan §A2): an office job in Hong Kong with one home-working
# day a week, remote flag set, and an EMPTY countries list — which v1 read as "Remote France".
HONG_KONG = dict(title="IT Support Engineer", location="Hong Kong", countries=[], remote=True,
                 description="Office based in Kowloon. Work From Home (WFH) option available one day per week.")


# -- formula ---------------------------------------------------------------------------------------


def test_distance_score_is_smooth_and_bounded():
    assert ld.distance_score(0, 50) == 1.0
    assert ld.distance_score(50, 50) == pytest.approx(ld.EDGE_SCORE)
    assert ld.distance_score(50.001, 50) == pytest.approx(ld.EDGE_SCORE, abs=1e-3)   # continuous at R
    assert ld.distance_score(100, 50) == pytest.approx(ld.FAR_FLOOR)
    assert ld.distance_score(1000, 50) == ld.FAR_FLOOR
    values = [ld.distance_score(d, 50) for d in range(0, 120, 5)]
    assert values == sorted(values, reverse=True)                                       # never increases


def test_road_distance_is_haversine_times_1_25():
    a = ld.assess(_job(location="13 - Marseille"), _cfg())
    assert a.place is not None and a.place.name == "Marseille"
    from src.geo.places import distance_km
    straight = distance_km((TOULON["lat"], TOULON["lon"]), (a.place.lat, a.place.lon))
    assert a.road_km == pytest.approx(straight * 1.25)


# -- remote eligibility ----------------------------------------------------------------------------


def test_hong_kong_hybrid_office_job_is_not_remote_france():
    a = ld.assess(_job(**HONG_KONG), _cfg())
    assert a.remote.kind != "remote_france" and not a.remote_accepted
    assert a.score < ld.REMOTE_UNKNOWN_SCORE                        # not even "worth a look" as remote
    scoring = build_scoring_config(load_scoring_config(str(ROOT / "config" / "scoring.yaml")), _profile(),
                                   load_filters(str(ROOT / "config" / "filters.yaml")), esco_synonyms={})
    remote_fr = _job("fr", title="IT Support Engineer", location="France", remote=True, work_mode="remote",
                     description="Poste en télétravail complet, France.")
    ranked = score_jobs_with_breakdown([_job("hk", **HONG_KONG), remote_fr], scoring)
    by_id = {j.id: (s, f) for j, s, f in ranked}
    assert by_id["hk"][1]["location_fit"] < by_id["fr"][1]["location_fit"]
    assert by_id["fr"][1]["location_fit"] == pytest.approx(ld.REMOTE_ACCEPTED_SCORE)


@pytest.mark.parametrize("fields", [
    HONG_KONG,
    dict(location="Remote - US", remote=True, description="Must reside in the US."),
    dict(location="London, United Kingdom", remote=True, description="You must have the right to work in the UK."),
    dict(location="Hong Kong", remote=True),
    dict(location="", remote=True, countries=["Singapore"]),
])
def test_offers_restricted_elsewhere_are_never_remote_france(fields):
    a = ld.assess(_job(**fields), _cfg())
    assert a.remote.kind != "remote_france"
    assert a.score < ld.REMOTE_ACCEPTED_SCORE


def test_unknown_remote_is_never_a_preferred_match():
    a = ld.assess(_job(remote=True, work_mode="remote"), _cfg(remote_policy={"remote_france": True,
                                                                             "remote_eu": True,
                                                                             "remote_worldwide": True}))
    assert a.remote.kind == "unknown" and not a.remote_accepted
    assert a.score == pytest.approx(ld.REMOTE_UNKNOWN_SCORE)
    assert a.score < ld.REMOTE_ACCEPTED_SCORE


def test_remote_kinds_score_per_policy():
    eu = _job(location="Europe", remote=True, work_mode="remote", description="Fully remote - EU timezone.")
    assert ld.assess(eu, _cfg()).score < ld.REMOTE_ACCEPTED_SCORE                       # EU not ticked
    # The profile can no longer tick EU (#343, France only), even when a file stored it.
    assert ld.assess(eu, _cfg(remote_policy={"remote_eu": True})).score < ld.REMOTE_ACCEPTED_SCORE
    # The scoring rule itself still honours a policy that ticks EU.
    cfg = _cfg()
    ticked = {**cfg, "remote_policy": {**cfg["remote_policy"], "remote_eu": True}}
    assert ld.assess(eu, ticked).score == pytest.approx(ld.REMOTE_ACCEPTED_SCORE)


# -- filter ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("strict,fields,excluded", [
    (False, dict(location="69 - Lyon"), True),                                 # the profile forces strict
    (True, dict(location="69 - Lyon"), True),                                  # on-site, commune, beyond 60 km
    (True, dict(location="06 - Nice"), True),                                  # ~150 km road > 60 km
    (True, dict(location="83 - Hyères"), False),                               # inside the radius
    (True, dict(location="Lyon", description="Rythme hybride : 2 jours de télétravail."), True),   # hybrid: office days
    (True, dict(location="69 - Lyon", work_mode="hybrid"), True),               # hybrid field, beyond 60 km
    (True, dict(location="83 - Hyères", work_mode="hybrid"), False),            # hybrid inside the radius
    (True, dict(location="Somewhere unknown"), False),                         # unknown place: never excluded
    (True, dict(location="Provence-Alpes-Côte d'Azur"), False),                # home region: may be close
    (True, dict(location="Île-de-France"), True),                              # whole region beyond the radius
    (True, dict(location="Auvergne-Rhône-Alpes"), True),
    (True, dict(location="Île-de-France", remote=True, work_mode="remote"), False),   # remote
    (True, dict(location="France"), False),                                    # country only: unknown
    (True, dict(location="France", remote=True, work_mode="remote"), False),   # remote
])
def test_strict_distance_is_the_only_distance_exclusion(strict, fields, excluded):
    cfg = _cfg(strict_distance=strict)
    assert ld.strict_distance_exclusion(ld.assess(_job(**fields), cfg), cfg) is excluded


def test_profile_always_strict_but_rule_honours_a_non_strict_config():
    # The profile can no longer turn strict off (owner decision 2026-12-08), even when a file stored it.
    assert _cfg(strict_distance=False)["strict_distance"] is True
    # The exclusion rule itself still honours a config that is not strict.
    cfg = {**_cfg(), "strict_distance": False}
    assert ld.strict_distance_exclusion(ld.assess(_job(location="69 - Lyon"), cfg), cfg) is False


def test_hybrid_is_excluded_when_the_policy_refuses_hybrid():
    base = _cfg(strict_distance=True)
    cfg = {**base, "remote_policy": {**base["remote_policy"], "hybrid": False}}
    job = _job(location="Lyon", description="Rythme hybride : 2 jours de télétravail.")
    assert ld.strict_distance_exclusion(ld.assess(job, cfg), cfg) is True


def test_profile_hybrid_is_always_accepted():
    # Every work mode is accepted (#343): a stored "hybrid: false" no longer applies.
    cfg = _cfg(strict_distance=True, remote_policy={"hybrid": False})
    assert cfg["remote_policy"]["hybrid"] is True
    job = _job(location="83 - Hyères", description="Rythme hybride : 2 jours de télétravail.")
    assert ld.strict_distance_exclusion(ld.assess(job, cfg), cfg) is False


def test_accepting_hybrid_does_not_lift_the_radius():
    # A hybrid offer far away still needs office days there (owner decision 2026-12-22).
    cfg = _cfg(strict_distance=True)
    assert cfg["remote_policy"]["hybrid"] is True
    job = _job(location="75 - Paris", description="Télétravail partiel possible, 2 jours par semaine.")
    assert ld.strict_distance_exclusion(ld.assess(job, cfg), cfg) is True


def test_department_precision_needs_a_margin_before_excluding():
    cfg = _cfg(strict_distance=True)
    near = ld.assess(_job(department="13"), cfg)            # Bouches-du-Rhône centre, ~90 km road
    assert near.place is not None and near.place.precision == "department"
    assert ld.strict_distance_exclusion(near, cfg) is False   # the département reaches into the radius
    far = ld.assess(_job(department="69"), cfg)
    assert ld.strict_distance_exclusion(far, cfg) is True


def test_home_known_only_at_department_precision_widens_the_margin():
    var_centre = {"name": "Var", "insee": None, "lat": 43.28103, "lon": 6.17463, "department": "83",
                  "precision": "department"}
    cfg = _cfg(strict_distance=True, home=var_centre, max_distance_km=60)
    marseille = ld.assess(_job(location="13 - Marseille"), cfg)      # ~80 km road from the Var centre
    assert marseille.road_km is not None and marseille.road_km > 60
    assert ld.strict_distance_exclusion(marseille, cfg) is False     # within 60 km + the home's margin
    lyon = ld.assess(_job(location="69 - Lyon"), cfg)
    assert ld.strict_distance_exclusion(lyon, cfg) is True


def test_department_column_overrides_a_disagreeing_town_resolution():
    # "Saint-Denis" alone is a homonym; the canonical column says Réunion (974), not the 93
    a = ld.assess(_job(location="Saint-Denis", department="974"), _cfg())
    assert a.place is not None and a.place.department == "974"
    # a town that does not exist in the stated département falls back to its centre
    b = ld.assess(_job(location="Lyon", department="83"), _cfg())
    assert b.place is not None and b.place.department == "83" and b.place.precision == "department"


def test_a_guessed_homonym_never_drives_a_strict_rejection():
    cfg = _cfg(strict_distance=True)
    a = ld.assess(_job(location="Bagneux"), cfg)                # largest homonym picked as "likely"
    assert a.place is not None and a.place.confidence == "likely" and a.road_km is not None
    assert a.road_km > 60
    assert ld.strict_distance_exclusion(a, cfg) is False


@pytest.mark.parametrize("fields,excluded", [
    (dict(location="Remote - US", remote=True, description="Must reside in the US."), True),   # explicit, US only
    (dict(location="Remote", remote=True, description="You must be authorized to work in the USA."), True),
    (dict(location="USA", remote=True, work_mode="remote"), False),                           # inferred only
    (dict(location="75 - Paris", remote=True, description="Must reside in the US."), False),  # placed in France
    (dict(location="France", remote=True, description="Télétravail complet"), False),
    # review #56, item 1: every case below was rejected before the fix
    (dict(location="Remote (US or EU)", remote=True, description="Python developer."), False),
    (dict(location="Remote", remote=True, description="Candidates must be located in the US or France."), False),
    (dict(location="Remote", remote=True, description="You will overlap with EST business hours."), False),
    (dict(location="Remote", remote=True, description="You must work some EST hours each day."), False),
    (dict(location="Remote", remote=True, description="Télétravail possible. Clients US only."), False),
    (dict(location="Berlin", description="You must be eligible to work in Germany."), False),   # on-site
    (dict(location="Remote", remote=True, description="Must reside in the US or the EU."), False),
    # owner-DB review: "only" qualifying a perk or a pay range says nothing about who may apply
    (dict(location="Remote", remote=True, description="Benefits: Federal Holidays (US Only) + volunteer days."), False),
    (dict(location="Remote", remote=True,
          description="Pay for residents of the United States only. This range reflects the role."), False),
    (dict(location="Remote", remote=True, description="US based applicants only $114,297-$235,319 USD."), False),
    (dict(location="Remote", remote=True, description="This role is fully remote - USA Only. About us."), True),
])
def test_remote_policy_excludes_only_explicit_restrictions_elsewhere(fields, excluded):
    job = _job(**fields)
    assert ld.remote_policy_exclusion(job, ld.assess(job, _cfg())) is excluded
    # ticking more remote kinds never turns a kept offer into a rejection
    wide = _cfg(remote_policy={"remote_france": True, "remote_eu": True, "remote_worldwide": True})
    assert ld.remote_policy_exclusion(job, ld.assess(job, wide)) is excluded


def test_excluded_departments_keep_their_v1_meaning():
    cfg = _cfg(excluded_departments=["13"])
    marseille = ld.assess(_job(location="13 - Marseille"), cfg)
    plain = ld.assess(_job(location="13 - Marseille"), _cfg())
    assert marseille.score <= ld.FRANCE_ONLY_SCORE < plain.score and marseille.proximity == 0.0
    assert "13" not in ld.ft_departments(cfg) and "13" in ld.ft_departments(_cfg())
    strict = _cfg(excluded_departments=["13"], strict_distance=True)
    assert ld.strict_distance_exclusion(ld.assess(_job(location="83 - Hyères"), strict), strict) is False


def test_filter_jobs_uses_the_new_checks_and_v1_profiles_are_unchanged():
    engine = load_filters(str(ROOT / "config" / "filters.yaml"))
    strict = build_filter_config(_profile(strict_distance=True), engine)
    jobs = [_job("lyon", location="69 - Lyon"), _job("us", location="Remote - US", remote=True,
                                                      description="Python developer. Must reside in the US.")]
    _ok, rejected = filter_jobs(jobs, strict)
    assert rejected == {"lyon": "distance", "us": "remote_policy"}
    v1 = build_filter_config(JobSearchProfile(target_domains=["software_development"]), engine)
    assert v1["location_distance"] is None
    for job in jobs:
        codes = {o.code: o for o in explain_filter_checks(job, v1)}
        assert codes["distance"].passed and codes["remote_policy"].passed


def test_proximity_bonus_decays_to_zero_at_the_edge():
    cfg = _cfg(max_distance_km=50)
    home = ld.assess(_job(location="83 - Toulon"), cfg)
    beyond = ld.assess(_job(location="13 - Marseille"), cfg)      # ~59 km road > 50 km
    assert home.proximity > 0.9 and beyond.proximity == 0.0


# -- France Travail départements -------------------------------------------------------------------


def test_ft_departments_cover_home_and_radius():
    codes = ld.ft_departments(_cfg())
    assert "83" in codes and "13" in codes and "06" not in codes and "69" not in codes
    wide = ld.ft_departments(_cfg(max_distance_km=150))
    assert {"04", "06", "13", "83", "84"} <= set(wide)
    centre_only = ld.ft_departments(_cfg(max_distance_km=5))
    assert centre_only == ["83"]                              # the home département is always read


# --- Indeed's region codes ("Montreuil, A8, France") --------------------------------------------

@pytest.mark.parametrize("location, department, region", [
    ("Montreuil, A8, France", "93", "11"),              # six communes in France, one in Île-de-France
    ("Valence, ARA, France", "26", "84"),
    ("Bordeaux, NA, France", "33", "75"),
    ("Marseille, B8, France", "13", "93"),
    ("La Défense, A8, France", None, "11"),             # not a commune: the region is known
    ("Cherbourg-Octeville, N, France", None, "28"),
    ("A8, France", None, "11"),
    ("Saint-Denis, DTM, France", "974", "04"),          # overseas, not Seine-Saint-Denis
])
def test_indeed_region_codes_are_read(location, department, region):
    place = resolve_place(location, ["FR"])
    assert place is not None and place.confidence == "exact"
    assert (place.department, place.region) == (department, region)


@pytest.mark.parametrize("location, countries", [
    ("Genève, GE, Suisse", ["CH"]), ("Montreuil, GE", None), ("NA", None)])
def test_a_region_code_is_only_read_in_indeeds_format(location, countries):
    place = resolve_place(location, countries)
    assert place is None or place.region not in ("44", "75")


def test_a_far_indeed_offer_with_a_region_code_is_excluded():
    cfg = _cfg(strict_distance=True)
    for location in ("Montreuil, A8, France", "La Défense, A8, France", "Saint-Denis, DTM, France"):
        assert ld.strict_distance_exclusion(ld.assess(_job(location=location), cfg), cfg) is True
    assert ld.strict_distance_exclusion(ld.assess(_job(location="Aubagne, B8, France"), cfg), cfg) is False
