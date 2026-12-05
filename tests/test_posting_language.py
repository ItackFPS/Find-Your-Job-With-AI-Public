"""Offers written in English are rejected; French, bilingual and short offers pass (#341)."""

from __future__ import annotations

from src.models.job import Job
from src.pipeline.filter import HARD_CHECKS, build_filter_config, filter_jobs, matches_posting_language
from src.pipeline.posting_language import detect_posting_language
from src.models.profile import JobSearchProfile

_FRENCH = ("Technicien support informatique H/F",
           "Nous recherchons un technicien pour notre équipe. Vous assurez le support des "
           "utilisateurs et la maintenance du parc informatique de l'entreprise. Le poste est "
           "basé à Toulon, avec des déplacements sur les sites de nos clients.")
_ENGLISH = ("IT Support Engineer",
            "We are looking for a support engineer to join our team. You will be responsible for "
            "the maintenance of the workstations and you have experience with Windows and Linux. "
            "This role is based in Paris and our team works with the latest tools.")
# French text full of English technical words stays French.
_FRENCH_WITH_JARGON = ("DevOps Engineer H/F",
                       "Vous rejoignez la team cloud pour le build et le run des pipelines CI/CD sur "
                       "Kubernetes, Terraform et AWS. Le poste est en full remote avec des points "
                       "réguliers avec les équipes de nos clients.")
_BILINGUAL = ("Ingénieur réseau / Network engineer",
              "Le poste est basé à Lyon et vous rejoignez une équipe réseau de dix personnes. "
              "The role is based in Lyon and you will join a network team of ten people.")


def _job(title: str, description: str) -> Job:
    return Job(job_id="j", title=title, description=description, source="indeed",
               url="https://example.com/j", company="ACME")


def test_detects_french_english_bilingual_and_short_texts() -> None:
    assert detect_posting_language(*_FRENCH) == "fr"
    assert detect_posting_language(*_ENGLISH) == "en"
    assert detect_posting_language(*_FRENCH_WITH_JARGON) == "fr"
    assert detect_posting_language(*_BILINGUAL) == "mixed"
    assert detect_posting_language("Python developer", "Django, PostgreSQL") is None
    assert detect_posting_language(None, None) is None


def test_the_check_rejects_only_english_offers() -> None:
    config = {"posting_language": "fr"}
    assert not matches_posting_language(_job(*_ENGLISH), config)
    for text in (_FRENCH, _FRENCH_WITH_JARGON, _BILINGUAL, ("Python developer", "")):
        assert matches_posting_language(_job(*text), config)


def test_the_check_is_inert_without_the_setting() -> None:
    assert matches_posting_language(_job(*_ENGLISH), {})
    assert build_filter_config(JobSearchProfile(), {"posting_language": None})["posting_language"] is None


def test_every_profile_targets_french_offers_and_the_filter_rejects_english_ones() -> None:
    config = build_filter_config(JobSearchProfile(), {})
    assert config["posting_language"] == "fr"
    assert "posting_language" in [c.code for c in HARD_CHECKS]
    english = _job(*_ENGLISH)
    _, rejected = filter_jobs([english], config)
    assert list(rejected.values()) == ["posting_language"]


def test_a_profile_is_always_french_whatever_an_older_file_stored() -> None:
    assert JobSearchProfile().languages == ["French"]
    assert JobSearchProfile(languages=["English", "German"]).languages == ["French"]
    assert JobSearchProfile.model_validate({"languages": []}).languages == ["French"]
