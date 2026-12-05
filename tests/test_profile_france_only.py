"""France only, all work modes (#343, owner decision 2026-12-04).

Whatever a profile stored, it loads with France as the only country, no extra region, remote
work from France and hybrid accepted, remote EU/worldwide not ticked, and every work mode.
The fields stay in the model so older profile files still load (owner answer Q1, 2026-12-05).
"""

from __future__ import annotations

from src.models.job import Job
from src.models.profile import GeographyPreferences, JobSearchProfile, RemotePolicy
from src.pipeline.filter import build_filter_config, matches_location

_ENGINE = {"remote_scope": {"european_keywords": ["europe", "eu"], "european_countries": ["Germany"],
                            "worldwide_keywords": ["worldwide"]}}


def _job(**kw) -> Job:
    base = dict(id="j", source="test", title="Développeur Python", company="c", url="http://x", description="")
    base.update(kw)
    return Job(**base)


def test_geography_is_france_only_whatever_was_stored():
    geo = GeographyPreferences(preferred_countries=["Germany"], allowed_regions=["Europe"])
    assert geo.preferred_countries == ["France"]
    assert geo.allowed_regions == []
    assert GeographyPreferences().preferred_countries == ["France"]
    assert GeographyPreferences().allowed_regions == []


def test_remote_policy_is_france_and_hybrid_only():
    policy = RemotePolicy(remote_france=False, remote_eu=True, remote_worldwide=True, hybrid=False)
    assert policy.model_dump() == {"remote_france": True, "remote_eu": False, "remote_worldwide": False,
                                   "hybrid": True}
    assert RemotePolicy().model_dump() == policy.model_dump()


def test_work_modes_are_all_on():
    assert JobSearchProfile(work_modes=["remote"]).work_modes == ["remote", "hybrid", "on-site"]
    assert JobSearchProfile().work_modes == ["remote", "hybrid", "on-site"]


def test_filter_rejects_remote_offers_placed_abroad():
    profile = JobSearchProfile(geography={"preferred_countries": ["France"], "allowed_regions": ["Europe"]})
    cfg = build_filter_config(profile, _ENGINE)
    assert cfg["locations"] == {"include": ["France"]}
    assert not matches_location(_job(location="Remote - Europe, Germany", countries=["Germany"], remote=True), cfg)
    assert not matches_location(_job(location="Berlin", countries=["Germany"], remote=True), cfg)
    assert matches_location(_job(location="Lyon, France", countries=["France"], remote=False), cfg)
    assert matches_location(_job(location="Remote", countries=[], remote=True), cfg)


def test_onsite_offer_abroad_is_rejected_whatever_countries_were_stored():
    for stored in ([], ["France", "Switzerland"]):
        profile = JobSearchProfile(geography={"preferred_countries": stored})
        cfg = build_filter_config(profile, _ENGINE)
        assert not matches_location(_job(location="Genève", countries=["Switzerland"], remote=False), cfg), stored
        assert matches_location(_job(location="Lyon, France", countries=["France"], remote=False), cfg), stored


def test_semantic_location_is_france():
    assert JobSearchProfile().to_semantic_info()["location"] == "France"


def test_old_profile_file_with_every_field_still_loads():
    education = [
        {"id": "edu-1", "qualification": "BTS", "level": 5},
        {"id": "edu-2", "qualification": "Licence", "level": 6},
        {"id": "edu-3", "qualification": "Master", "level": 7, "in_progress": True},
    ]
    profile = JobSearchProfile(**{
        "geography": {"preferred_countries": ["France", "Belgium"], "allowed_regions": ["Europe"],
                      "remote_policy": {"remote_eu": True, "hybrid": False},
                      "location_preferences": [{"type": "department", "value": "83"}]},
        "work_modes": ["remote"],
        "profile_version": 2,
        "experiences": [{"id": "exp-1", "role": "Technicien", "start": "2022-01"}],
        "education": education,
    })
    assert profile.geography.allowed_regions == []
    assert profile.geography.remote_policy.remote_eu is False
    assert len(profile.geography.location_preferences) == 1
    assert len(profile.experiences) == 1
    assert [e.id for e in profile.education] == ["edu-1", "edu-2", "edu-3"]
