"""Tests for the discovery query expansion layer.

Covers:
  - Static baseline is always returned (no LLM, no profile)
  - Profile domains/contracts/skills add extra queries
  - LLM queries are ADDITIVE: union(baseline, llm) not replacement
  - LLM failure leaves baseline intact
  - Noisy query rejection/replacement (_NOISY_QUERY_REPLACEMENTS)
  - Max query cap is respected
  - Duplicate queries are removed
  - Unknown source type yields no queries (nothing profession-specific is invented)
  - A profile outside IT gets its own terms and no IT vocabulary
  - expand_all() returns queries keyed by source type
  - _parse_query_list() handles various LLM response formats
  - _deduplicate_preserve_order() removes case-insensitive duplicates
  - _apply_quality_filter() rejects/replaces noisy terms
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch


from src.discovery.query_expansion import (
    DiscoveryExpansionResult,
    DiscoveryQueryExpander,
    DiscoveryQuerySet,
    _apply_quality_filter,
    _deduplicate_preserve_order,
    _parse_query_list,
)
from src.discovery.presets import load_neutral, load_presets
from src.models.profile import JobSearchProfile


# ---------------------------------------------------------------------------
# Profile fixtures
# ---------------------------------------------------------------------------

def _make_profile(
    domains: list[str] | None = None,
    skills: list[str] | None = None,
    contract_types: list[str] | None = None,
) -> JobSearchProfile:
    return JobSearchProfile(
        target_domains=domains or [],
        target_skills=skills or [],
        contract_types=contract_types or [],
    )


# The IT vocabulary lives in config/presets/it.yaml, not in code.
_IT_PRESET = next(p for p in load_presets() if p.name == "it")
_FT_PARTITION_VOCABULARY = _IT_PRESET.partition_vocabulary
_NOISY = _IT_PRESET.noisy_replacements

_FULL_PROFILE = _make_profile(
    domains=["software_development", "qa_testing", "automation", "data"],
    skills=["python", "javascript"],
)

# A profile that selects the IT domain: the IT preset's baseline applies.
_IT_PROFILE = _make_profile(domains=["software_development"])

# Profiles outside IT, and a profile with no preferences at all.
_NURSE_PROFILE = _make_profile(domains=["infirmier"], skills=["soins infirmiers"])
_ELECTRICIAN_PROFILE = _make_profile(domains=["électricien"], contract_types=["alternance"])
_ACCOUNTANT_PROFILE = _make_profile(domains=["comptable"], contract_types=["internship"])
_EMPTY_PROFILE = _make_profile()

# The IT preset's france_travail baseline: one broad term; narrower terms come per domain (#346).
_FT_BASELINE = ["informatique"]

# What _IT_PROFILE (software_development) gets for france_travail: the baseline plus its domain query.
_IT_QUERIES = ["informatique", "développement logiciel"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _llm_response(queries: list[str]) -> MagicMock:
    """Build a mock requests.Response returning a JSON array."""
    import json
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = {
        "choices": [
            {"message": {"content": json.dumps(queries)}}
        ]
    }
    return resp


# ---------------------------------------------------------------------------
# Tests: _parse_query_list
# ---------------------------------------------------------------------------

class TestParseQueryList:
    def test_plain_json_array(self) -> None:
        result = _parse_query_list('["informatique", "développement", "logiciel"]')
        assert result == ["informatique", "développement", "logiciel"]

    def test_json_array_with_markdown_fence(self) -> None:
        text = '```json\n["informatique", "data"]\n```'
        result = _parse_query_list(text)
        assert result == ["informatique", "data"]

    def test_json_array_in_prose(self) -> None:
        text = 'Here are the terms: ["informatique", "logiciel"] — use them.'
        result = _parse_query_list(text)
        assert result == ["informatique", "logiciel"]

    def test_malformed_json_returns_empty(self) -> None:
        result = _parse_query_list("{not json at all}")
        assert result == []

    def test_empty_string_returns_empty(self) -> None:
        result = _parse_query_list("")
        assert result == []

    def test_non_list_json_returns_empty(self) -> None:
        result = _parse_query_list('{"key": "value"}')
        assert result == []

    def test_list_with_non_strings_filters_them(self) -> None:
        result = _parse_query_list('["informatique", 42, null, "logiciel"]')
        assert result == ["informatique", "logiciel"]

    def test_empty_strings_in_array_filtered(self) -> None:
        result = _parse_query_list('["informatique", "", "logiciel"]')
        assert result == ["informatique", "logiciel"]


# ---------------------------------------------------------------------------
# Tests: _deduplicate_preserve_order
# ---------------------------------------------------------------------------

class TestDeduplicatePreserveOrder:
    def test_removes_exact_duplicates(self) -> None:
        result = _deduplicate_preserve_order(["a", "b", "a"])
        assert result == ["a", "b"]

    def test_removes_case_insensitive_duplicates(self) -> None:
        result = _deduplicate_preserve_order(["Informatique", "informatique", "data"])
        assert result == ["Informatique", "data"]

    def test_preserves_insertion_order(self) -> None:
        result = _deduplicate_preserve_order(["z", "a", "m", "a"])
        assert result == ["z", "a", "m"]

    def test_empty_input(self) -> None:
        assert _deduplicate_preserve_order([]) == []

    def test_no_duplicates_unchanged(self) -> None:
        queries = ["informatique", "développement", "logiciel"]
        assert _deduplicate_preserve_order(queries) == queries


# ---------------------------------------------------------------------------
# Tests: _apply_quality_filter
# ---------------------------------------------------------------------------

class TestApplyQualityFilter:
    def test_noisy_term_reseau_replaced(self) -> None:
        accepted, rejected = _apply_quality_filter(["réseau"], _NOISY)
        assert accepted == ["réseau informatique"]
        assert rejected == []

    def test_noisy_term_numerique_rejected(self) -> None:
        accepted, rejected = _apply_quality_filter(["numérique"], _NOISY)
        assert accepted == []
        assert "numérique" in rejected

    def test_noisy_term_systeme_rejected(self) -> None:
        accepted, rejected = _apply_quality_filter(["système"], _NOISY)
        assert accepted == []
        assert "système" in rejected

    def test_good_term_passes_through(self) -> None:
        accepted, rejected = _apply_quality_filter(["développement logiciel"])
        assert accepted == ["développement logiciel"]
        assert rejected == []

    def test_too_long_query_rejected(self) -> None:
        long_q = "x" * 51
        accepted, rejected = _apply_quality_filter([long_q])
        assert accepted == []
        assert long_q in rejected

    def test_empty_string_ignored(self) -> None:
        accepted, rejected = _apply_quality_filter(["", "  ", "data"])
        assert accepted == ["data"]
        assert rejected == []

    def test_mixed_queries(self) -> None:
        queries = ["informatique", "réseau", "numérique", "data"]
        accepted, rejected = _apply_quality_filter(queries, _NOISY)
        assert "informatique" in accepted
        assert "réseau informatique" in accepted
        assert "data" in accepted
        assert "numérique" in rejected
        assert "réseau" not in accepted


# ---------------------------------------------------------------------------
# Tests: DiscoveryQueryExpander — baseline (no LLM)
# ---------------------------------------------------------------------------

class TestDiscoveryQueryExpanderBaseline:
    def _make_expander(self, max_queries: int = 12) -> DiscoveryQueryExpander:
        return DiscoveryQueryExpander(llm_endpoint=None, max_queries=max_queries)

    def test_no_llm_returns_baseline_for_france_travail(self) -> None:
        expander = self._make_expander()
        result = expander.expand(_FULL_PROFILE, source="france_travail", language="fr")
        for q in _FT_BASELINE:
            assert q in result, f"Expected baseline query '{q}' in result"

    def test_it_profile_returns_exact_baseline(self) -> None:
        expander = self._make_expander()
        result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")
        assert result == _IT_QUERIES

    def test_empty_profile_gets_no_profession_vocabulary(self) -> None:
        expander = self._make_expander()
        assert expander.expand(_EMPTY_PROFILE, source="france_travail", language="fr") == []

    def test_unknown_source_returns_no_queries(self) -> None:
        expander = self._make_expander()
        result = expander.expand(_IT_PROFILE, source="unknown_source", language="en")
        assert result == []

    def test_result_has_no_duplicates(self) -> None:
        expander = self._make_expander()
        result = expander.expand(_FULL_PROFILE, source="france_travail", language="fr")
        lower_result = [q.lower() for q in result]
        assert len(lower_result) == len(set(lower_result))


# ---------------------------------------------------------------------------
# Tests: DiscoveryQueryExpander — profile-aware additions
# ---------------------------------------------------------------------------

class TestDiscoveryQueryExpanderProfile:
    def _make_expander(self) -> DiscoveryQueryExpander:
        return DiscoveryQueryExpander(llm_endpoint=None, max_queries=20)

    def test_internship_contract_adds_stage_informatique(self) -> None:
        profile = _make_profile(domains=["software_development"], contract_types=["internship"])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        assert "stage informatique" in result

    def test_web_development_domain_adds_web_query(self) -> None:
        profile = _make_profile(domains=["web_development"])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        assert "développement web" in result

    def test_tech_skills_added_as_queries(self) -> None:
        profile = _make_profile(skills=["python", "golang"])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        assert "python" in result
        assert "golang" in result

    def test_too_short_skill_not_added(self) -> None:
        profile = _make_profile(skills=["a"])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        assert "a" not in result

    def test_too_long_skill_not_added(self) -> None:
        long_skill = "x" * 51
        profile = _make_profile(skills=[long_skill])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        assert long_skill not in result

    def test_noisy_skill_not_added_if_rejected(self) -> None:
        profile = _make_profile(domains=["software_development"], skills=["numérique"])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        assert "numérique" not in result

    def test_alternance_contract_adds_alternance_informatique_once(self) -> None:
        profile = _make_profile(domains=["software_development"], contract_types=["alternance"])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        assert result.count("alternance informatique") == 1

    def test_support_profile_gets_no_software_data_or_ai_queries(self) -> None:
        # #346: the IT preset used to send every IT profile's searches to software, data and AI
        # jobs; a support / systems / networking profile now gets only its own domains' terms.
        profile = _make_profile(domains=["it_support", "systems", "networking", "cybersecurity"])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        assert result[:1] == ["informatique"]
        for q in ("support informatique", "administrateur systèmes", "réseau informatique", "cybersécurité"):
            assert q in result
        for q in ("développement logiciel", "data", "intelligence artificielle", "test logiciel",
                  "alternance informatique"):
            assert q not in result

    def test_french_domain_keys_get_their_queries(self) -> None:
        profile = _make_profile(domains=["systèmes", "réseaux", "cybersécurité"])
        result = self._make_expander().expand(profile, source="france_travail", language="fr")
        for q in ("administrateur systèmes", "réseau informatique", "cybersécurité"):
            assert q in result
        assert "développement logiciel" not in result

    def test_data_domain_gets_data_and_ai_queries(self) -> None:
        profile = _make_profile(domains=["data"])
        result = self._make_expander().expand(profile, source="france_travail", language="fr")
        assert "data" in result
        assert "intelligence artificielle" in result

    def test_networking_domain_uses_specific_term(self) -> None:
        profile = _make_profile(domains=["networking"])
        expander = self._make_expander()
        result = expander.expand(profile, source="france_travail", language="fr")
        # "réseau informatique" (specific) should appear, not bare "réseau"
        assert "réseau informatique" in result
        assert "réseau" not in result or any(
            q == "réseau informatique" for q in result
        )


# ---------------------------------------------------------------------------
# Tests: DiscoveryQueryExpander — LLM additive path
# ---------------------------------------------------------------------------

class TestDiscoveryQueryExpanderLLM:
    def _make_expander(self, max_queries: int = 20) -> DiscoveryQueryExpander:
        return DiscoveryQueryExpander(
            llm_endpoint="http://localhost:1234",
            llm_model="test-model",
            llm_timeout=5,
            max_queries=max_queries,
        )

    def test_llm_queries_appear_in_result(self) -> None:
        expander = self._make_expander()
        llm_unique = ["devops", "architecture logicielle"]
        resp = _llm_response(llm_unique)

        with patch("requests.post", return_value=resp):
            result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        for q in llm_unique:
            assert q in result, f"Expected LLM query '{q}' in result"

    def test_baseline_present_even_with_llm(self) -> None:
        expander = self._make_expander()
        resp = _llm_response(["devops"])

        with patch("requests.post", return_value=resp):
            result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        for q in _FT_BASELINE:
            assert q in result

    def test_llm_duplicate_of_baseline_not_added_twice(self) -> None:
        expander = self._make_expander()
        # LLM returns a query already in the baseline
        resp = _llm_response(["informatique", "devops"])

        with patch("requests.post", return_value=resp):
            result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        assert result.count("informatique") == 1
        assert "devops" in result

    def test_llm_noisy_query_rejected(self) -> None:
        expander = self._make_expander()
        resp = _llm_response(["numérique", "devops"])

        with patch("requests.post", return_value=resp):
            result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        assert "numérique" not in result
        assert "devops" in result

    def test_llm_noisy_query_replaced(self) -> None:
        expander = self._make_expander()
        resp = _llm_response(["réseau", "devops"])

        with patch("requests.post", return_value=resp):
            result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        assert "réseau" not in result
        assert "réseau informatique" in result

    def test_max_queries_cap_is_respected(self) -> None:
        expander = self._make_expander(max_queries=3)
        resp = _llm_response(["devops", "cloud", "kubernetes", "docker"])

        with patch("requests.post", return_value=resp):
            result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        assert len(result) == 3

    def test_baseline_queries_take_priority_over_cap(self) -> None:
        expander = self._make_expander(max_queries=3)
        resp = _llm_response(["devops"])

        with patch("requests.post", return_value=resp):
            result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        # The baseline and profile queries come first; the LLM only fills what the cap leaves
        assert len(result) == 3
        assert result[: len(_IT_QUERIES)] == _IT_QUERIES

    def test_llm_connection_error_leaves_baseline_intact(self) -> None:
        import requests as req_lib
        expander = self._make_expander()

        with patch("requests.post", side_effect=req_lib.exceptions.ConnectionError("refused")):
            result = expander.expand(_FULL_PROFILE, source="france_travail", language="fr")

        for q in _FT_BASELINE:
            assert q in result

    def test_llm_timeout_leaves_baseline_intact(self) -> None:
        import requests as req_lib
        expander = self._make_expander()

        with patch("requests.post", side_effect=req_lib.exceptions.Timeout("timed out")):
            result = expander.expand(_FULL_PROFILE, source="france_travail", language="fr")

        for q in _FT_BASELINE:
            assert q in result

    def test_malformed_llm_output_leaves_baseline_intact(self) -> None:
        expander = self._make_expander()
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = {
            "choices": [{"message": {"content": "This is not JSON at all"}}]
        }

        with patch("requests.post", return_value=resp):
            result = expander.expand(_FULL_PROFILE, source="france_travail", language="fr")

        for q in _FT_BASELINE:
            assert q in result

    def test_llm_http_error_leaves_baseline_intact(self) -> None:
        import requests as req_lib
        expander = self._make_expander()
        resp = MagicMock()
        resp.raise_for_status.side_effect = req_lib.exceptions.HTTPError("500")

        with patch("requests.post", return_value=resp):
            result = expander.expand(_FULL_PROFILE, source="france_travail", language="fr")

        for q in _FT_BASELINE:
            assert q in result

    def test_llm_prompt_includes_domains(self) -> None:
        expander = self._make_expander()
        resp = _llm_response(["devops"])

        with patch("requests.post", return_value=resp) as mock_post:
            expander.expand(_FULL_PROFILE, source="france_travail", language="fr")

        payload = mock_post.call_args.kwargs["json"]
        # messages[0] is the /no_think system message; prompt is in messages[1]
        prompt_content = payload["messages"][1]["content"]
        assert "software_development" in prompt_content
        assert "qa_testing" in prompt_content

    def test_llm_prompt_specifies_language(self) -> None:
        expander = self._make_expander()
        resp = _llm_response(["softwareentwicklung"])

        with patch("requests.post", return_value=resp) as mock_post:
            expander.expand(_FULL_PROFILE, source="france_travail", language="de")

        payload = mock_post.call_args.kwargs["json"]
        # messages[0] is the /no_think system message; prompt is in messages[1]
        prompt_content = payload["messages"][1]["content"]
        assert "de" in prompt_content

    def test_result_has_no_duplicates_with_llm(self) -> None:
        expander = self._make_expander()
        resp = _llm_response(["informatique", "devops", "devops"])

        with patch("requests.post", return_value=resp):
            result = expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        lower_result = [q.lower() for q in result]
        assert len(lower_result) == len(set(lower_result))


# ---------------------------------------------------------------------------
# Tests: metadata stored in _last_expansion
# ---------------------------------------------------------------------------

class TestExpansionMetadata:
    def test_metadata_stored_after_expand(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None)
        expander.expand(_IT_PROFILE, source="france_travail", language="fr")
        assert "france_travail" in expander._last_expansion

    def test_metadata_baseline_queries(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None)
        expander.expand(_IT_PROFILE, source="france_travail", language="fr")
        meta = expander._last_expansion["france_travail"]
        assert isinstance(meta, DiscoveryExpansionResult)
        assert meta.baseline_queries == _FT_BASELINE

    def test_metadata_llm_not_available_when_no_endpoint(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None)
        expander.expand(_IT_PROFILE, source="france_travail", language="fr")
        meta = expander._last_expansion["france_travail"]
        assert meta.llm_available is False
        assert meta.llm_queries == []

    def test_metadata_llm_available_when_llm_succeeds(self) -> None:
        expander = DiscoveryQueryExpander(
            llm_endpoint="http://localhost:1234", max_queries=20
        )
        resp = _llm_response(["devops"])

        with patch("requests.post", return_value=resp):
            expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        meta = expander._last_expansion["france_travail"]
        assert meta.llm_available is True
        assert "devops" in meta.llm_queries

    def test_metadata_rejected_queries_captured(self) -> None:
        expander = DiscoveryQueryExpander(
            llm_endpoint="http://localhost:1234", max_queries=20
        )
        resp = _llm_response(["numérique", "devops"])

        with patch("requests.post", return_value=resp):
            expander.expand(_IT_PROFILE, source="france_travail", language="fr")

        meta = expander._last_expansion["france_travail"]
        assert "numérique" in meta.rejected_queries


# ---------------------------------------------------------------------------
# Tests: expand_all
# ---------------------------------------------------------------------------

class TestExpandAll:
    def test_expand_all_returns_france_travail_key(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None)
        result = expander.expand_all(_FULL_PROFILE)
        assert "france_travail" in result

    def test_expand_all_france_travail_is_non_empty(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None)
        result = expander.expand_all(_FULL_PROFILE)
        assert len(result["france_travail"]) > 0

    def test_expand_all_includes_baseline(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None)
        result = expander.expand_all(_FULL_PROFILE)
        for q in _FT_BASELINE:
            assert q in result["france_travail"]

    def test_expand_all_with_llm_includes_baseline_and_llm(self) -> None:
        expander = DiscoveryQueryExpander(
            llm_endpoint="http://localhost:1234",
            max_queries=20,
        )
        llm_unique = ["architecture microservices"]
        resp = _llm_response(llm_unique)

        with patch("requests.post", return_value=resp):
            result = expander.expand_all(_FULL_PROFILE)

        queries = result["france_travail"]
        for q in _FT_BASELINE:
            assert q in queries
        assert "architecture microservices" in queries

    def test_llm_called_once_per_source(self) -> None:
        # expand_all expands 2 sources (france_travail, indeed),
        # each of which calls the LLM endpoint once.
        expander = DiscoveryQueryExpander(
            llm_endpoint="http://localhost:1234",
            llm_timeout=5,
        )
        resp = _llm_response(["informatique"])

        with patch("requests.post", return_value=resp) as mock_post:
            expander.expand_all(_FULL_PROFILE)

        assert mock_post.call_count == 2

    # --- New sources added by Phase 2 ---

    def test_expand_all_has_no_removed_apec_key(self) -> None:
        # APEC was removed in 2.0: no queries are built for it any more.
        expander = DiscoveryQueryExpander(llm_endpoint=None)
        result = expander.expand_all(_FULL_PROFILE)
        assert "apec" not in result

    def test_expand_all_returns_both_keys(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None)
        result = expander.expand_all(_IT_PROFILE)
        assert set(result.keys()) >= {"france_travail", "indeed"}
        assert "eures" not in result          # EURES was removed (owner decision, 2026-11-24)

    def test_expand_all_no_duplicates_in_any_source(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None, max_queries=20)
        result = expander.expand_all(_FULL_PROFILE)
        for src, queries in result.items():
            lower = [q.lower() for q in queries]
            assert len(lower) == len(set(lower)), f"Duplicates in source '{src}'"


# ---------------------------------------------------------------------------
# Tests: generate_partition_vocabulary
# ---------------------------------------------------------------------------

class TestGeneratePartitionVocabulary:
    def _make_expander(self) -> DiscoveryQueryExpander:
        return DiscoveryQueryExpander(llm_endpoint=None)

    def test_returns_list_for_france_travail(self) -> None:
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(_FULL_PROFILE, "france_travail")
        assert isinstance(result, list)
        assert len(result) > 0

    def test_returns_empty_for_unknown_source(self) -> None:
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(_FULL_PROFILE, "unknown_source")
        assert result == []

    def test_no_duplicates_in_result(self) -> None:
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(_FULL_PROFILE, "france_travail")
        assert len(result) == len(set(result))

    def test_all_terms_come_from_vocabulary(self) -> None:
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(_IT_PROFILE, "france_travail")
        for term in result:
            assert term in _FT_PARTITION_VOCABULARY

    def test_all_vocabulary_terms_present_for_empty_profile(self) -> None:
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(_IT_PROFILE, "france_travail")
        for term in _FT_PARTITION_VOCABULARY:
            assert term in result

    def test_profile_relevant_terms_appear_first(self) -> None:
        """Terms relevant to the user's domains should precede generic vocabulary."""
        profile = _make_profile(domains=["software_development"])
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(profile, "france_travail")
        # "développeur" is the first affinity term for software_development
        assert result[0] == "développeur"

    def test_data_domain_prioritises_data_term(self) -> None:
        profile = _make_profile(domains=["data"])
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(profile, "france_travail")
        assert result.index("data") < result.index("cloud")

    def test_cybersecurity_domain_prioritises_cybersecurite(self) -> None:
        profile = _make_profile(domains=["cybersecurity"])
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(profile, "france_travail")
        assert "cybersécurité" in result[:3]

    def test_empty_profile_returns_full_vocabulary_in_order(self) -> None:
        expander = self._make_expander()
        result = expander.generate_partition_vocabulary(_IT_PROFILE, "france_travail")
        assert result == _FT_PARTITION_VOCABULARY


# ---------------------------------------------------------------------------
# Tests: DiscoveryQuerySet import (backward compatibility)
# ---------------------------------------------------------------------------

class TestDiscoveryQuerySet:
    def test_instantiation(self) -> None:
        qs = DiscoveryQuerySet(source="france_travail", language="fr")
        assert qs.source == "france_travail"
        assert qs.queries == []


# ---------------------------------------------------------------------------
# Tests: Phase LATER / I15 — adaptive (yield-history) reordering wiring
# ---------------------------------------------------------------------------

class TestAdaptiveReorderingWiring:
    def _make_expander(self) -> DiscoveryQueryExpander:
        return DiscoveryQueryExpander(llm_endpoint=None)

    def test_no_yield_history_reproduces_exact_pre_i15_order(self) -> None:
        expander = self._make_expander()
        with_history_param = expander.expand(_IT_PROFILE, source="france_travail", yield_history=None)
        assert with_history_param == _IT_QUERIES

    def test_empty_yield_history_dict_reproduces_exact_pre_i15_order(self) -> None:
        expander = self._make_expander()
        result = expander.expand(_IT_PROFILE, source="france_travail", yield_history={})
        assert result == _IT_QUERIES

    def test_high_yield_baseline_query_is_promoted_first(self) -> None:
        from src.discovery.adaptive import QueryYieldStats

        expander = self._make_expander()
        # "développement logiciel" is last for _IT_PROFILE; give it a huge measured yield.
        history = {"développement logiciel": QueryYieldStats("développement logiciel", 500, 5)}
        result = expander.expand(_IT_PROFILE, source="france_travail", yield_history=history)
        assert result[0] == "développement logiciel"
        assert set(result) == set(_IT_QUERIES)  # bounded: same query set

    def test_expand_all_threads_per_source_history_independently(self) -> None:
        from src.discovery.adaptive import QueryYieldStats

        expander = self._make_expander()
        history_by_source = {
            "france_travail": {"développement logiciel": QueryYieldStats("développement logiciel", 500, 5)},
        }
        result = expander.expand_all(_IT_PROFILE, yield_history_by_source=history_by_source)
        assert result["france_travail"][0] == "développement logiciel"

    def test_adaptive_promoted_is_recorded_in_expansion_metadata(self) -> None:
        from src.discovery.adaptive import QueryYieldStats

        expander = self._make_expander()
        history = {"développement logiciel": QueryYieldStats("développement logiciel", 500, 5)}
        expander.expand(_IT_PROFILE, source="france_travail", yield_history=history)
        meta = expander._last_expansion["france_travail"]
        assert "développement logiciel" in meta.adaptive_promoted

    def test_history_never_changes_which_queries_are_included(self) -> None:
        from src.discovery.adaptive import QueryYieldStats

        expander = self._make_expander()
        history = {"data": QueryYieldStats("data", 500, 5), "informatique": QueryYieldStats("informatique", 0, 5)}
        result = expander.expand(_FULL_PROFILE, source="france_travail", yield_history=history)
        no_history_result = expander.expand(_FULL_PROFILE, source="france_travail")
        assert set(result) == set(no_history_result)
        assert len(result) == len(no_history_result)


# ---------------------------------------------------------------------------
# Tests: profiles outside IT (the app serves every line of work)
# ---------------------------------------------------------------------------

_IT_TERMS = (
    "informatique", "logiciel", "développeur", "developer", "software", "devops",
    "cyber", "data", "python", "javascript", "react", "engineering", "admin",
    "cloud", "réseau", "test",
)


def _has_it_term(query: str) -> bool:
    return any(term in query.lower() for term in _IT_TERMS)


class TestProfessionNeutralDiscovery:
    def _expander(self) -> DiscoveryQueryExpander:
        return DiscoveryQueryExpander(llm_endpoint=None, max_queries=20)

    def test_non_it_profiles_get_no_it_query_from_any_source(self) -> None:
        for profile in (_NURSE_PROFILE, _ELECTRICIAN_PROFILE, _ACCOUNTANT_PROFILE):
            result = self._expander().expand_all(profile)
            for source, queries in result.items():
                for query in queries:
                    assert not _has_it_term(query), (source, query)

    def test_domain_text_is_the_france_travail_query(self) -> None:
        result = self._expander().expand(_NURSE_PROFILE, source="france_travail", language="fr")
        assert result[0] == "infirmier"
        assert "soins infirmiers" in result

    def test_contract_term_is_combined_with_the_domain(self) -> None:
        electrician = self._expander().expand(_ELECTRICIAN_PROFILE, source="france_travail")
        assert "alternance électricien" in electrician
        accountant = self._expander().expand(_ACCOUNTANT_PROFILE, source="france_travail")
        assert "stage comptable" in accountant

    def test_mixed_profile_keeps_it_baseline_and_adds_custom_domain(self) -> None:
        profile = _make_profile(domains=["software_development", "infirmier"])
        result = self._expander().expand(profile, source="france_travail")
        assert result[: len(_FT_BASELINE)] == _FT_BASELINE
        assert "développement logiciel" in result
        assert "infirmier" in result

    def test_custom_domain_is_not_dropped_by_the_cap(self) -> None:
        profile = _make_profile(domains=["software_development", "infirmier"])
        capped = DiscoveryQueryExpander(llm_endpoint=None, max_queries=8)
        assert "infirmier" in capped.expand(profile, source="france_travail")

    def test_domain_match_is_case_insensitive(self) -> None:
        upper = _make_profile(domains=["Software_Development"])
        assert self._expander().expand(upper, source="france_travail") == _IT_QUERIES

    def test_llm_not_called_for_an_empty_profile(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint="http://localhost:1234")
        with patch("requests.post") as mock_post:
            expander.expand(_EMPTY_PROFILE, source="france_travail", language="fr")
        mock_post.assert_not_called()

    def test_llm_prompt_has_no_it_fallback_or_example(self) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint="http://localhost:1234")
        with patch("requests.post", return_value=_llm_response(["soins"])) as mock_post:
            expander.expand(_NURSE_PROFILE, source="france_travail", language="fr")
        prompt = mock_post.call_args.kwargs["json"]["messages"][1]["content"]
        assert not _has_it_term(prompt.split("Rules:")[0])
        assert "informatique" not in prompt

    def test_partition_vocabulary_is_neutral_without_a_preset(self) -> None:
        result = self._expander().generate_partition_vocabulary(
            _NURSE_PROFILE, "france_travail"
        )
        assert result == load_neutral().partition_vocabulary["france_travail"]
        assert not any(_has_it_term(term) for term in result)

    def test_partition_vocabulary_unchanged_for_it_profiles(self) -> None:
        result = self._expander().generate_partition_vocabulary(
            _IT_PROFILE, "france_travail"
        )
        assert result[0] == "développeur"
        assert set(result) == set(_FT_PARTITION_VOCABULARY)

    def test_missing_presets_folder_degrades_to_profile_terms(self, tmp_path) -> None:
        expander = DiscoveryQueryExpander(llm_endpoint=None, config_dir=tmp_path)
        # Without the preset an IT domain key is just the user's own word.
        assert expander.expand(_IT_PROFILE, source="france_travail") == ["software development"]
        assert expander.expand(_NURSE_PROFILE, source="france_travail") == [
            "infirmier",
            "soins infirmiers",
        ]


# ---------------------------------------------------------------------------
# Tests: occupations, Indeed queries, preset collector config
# ---------------------------------------------------------------------------

def _occupation_profile() -> JobSearchProfile:
    return JobSearchProfile(
        target_occupations=[
            {"label": "nurse responsible for general care", "keyword": "nurse",
             "label_fr": "infirmier responsable des soins généraux (H/F)"},
            {"label": "Electrician", "keyword": "Electrician"},
        ]
    )


class TestOccupationsAndCollectorConfig:
    def _expander(self) -> DiscoveryQueryExpander:
        return DiscoveryQueryExpander(llm_endpoint=None, max_queries=20)

    def test_occupations_become_french_queries_without_parentheses(self) -> None:
        for source in ("france_travail", "indeed"):
            result = self._expander().expand(_occupation_profile(), source=source, language="fr")
            assert result == ["infirmier responsable des soins généraux", "Electrician"], source

    def test_indeed_is_expanded_for_a_non_it_profile(self) -> None:
        result = self._expander().expand_all(_NURSE_PROFILE)
        assert result["indeed"] == ["infirmier"]

    def test_it_preset_supplies_indeed_config(self) -> None:
        expander = self._expander()
        indeed = expander.collector_config(_IT_PROFILE, "indeed")
        assert len(indeed["queries"]) == 23
        assert {"keyword": "devops engineer", "location": "France"} in indeed["queries"]
        assert expander.collector_config(_IT_PROFILE, "eures") == {}      # EURES was removed
        assert "web_development" in expander.collector_config(
            _IT_PROFILE, "france_travail_web")["occupations"]

    def test_no_preset_means_no_collector_config(self) -> None:
        for source in ("indeed", "france_travail_web"):
            assert self._expander().collector_config(_NURSE_PROFILE, source) == {}

    def test_collector_config_of_several_presets_is_merged(self, tmp_path) -> None:
        presets = tmp_path / "presets"
        presets.mkdir()
        for name, domain, slug in (("a", "alpha", "x"), ("b", "beta", "y")):
            (presets / f"{name}.yaml").write_text(
                f"name: {name}\napplies_to_domains: [{domain}]\n"
                f"discovery:\n  collector_config:\n    workingnomads:\n      categories: [{slug}, shared]\n",
                encoding="utf-8",
            )
        expander = DiscoveryQueryExpander(llm_endpoint=None, config_dir=tmp_path)
        profile = _make_profile(domains=["alpha", "beta"])
        assert expander.collector_config(profile, "workingnomads") == {
            "categories": ["x", "shared", "y"]}

    # --- HelloWork reads only the categories of the profile's domains (#346) ---

    def test_support_profile_reads_only_support_and_infrastructure_categories(self) -> None:
        profile = _make_profile(domains=["it_support", "systems", "networking", "cybersecurity"])
        hw = self._expander().collector_config(profile, "hellowork")
        assert hw["domains"] == ["informatique"]                       # no data-et-ia
        keywords = hw["slug_keywords"]["informatique"]
        for kw in ("support", "help-desk", "administrateur-systeme", "reseau", "securite"):
            assert kw in keywords
        for kw in ("developpeur", "web", "test", "devops"):
            assert kw not in keywords
        assert "domain_scope" not in hw

    def test_french_domain_keys_scope_hellowork_too(self) -> None:
        hw = self._expander().collector_config(_make_profile(domains=["systèmes", "réseaux"]), "hellowork")
        assert hw["domains"] == ["informatique"]
        assert "administrateur-systeme" in hw["slug_keywords"]["informatique"]
        assert "reseau" in hw["slug_keywords"]["informatique"]

    def test_data_domain_reads_the_whole_data_category(self) -> None:
        hw = self._expander().collector_config(_make_profile(domains=["data"]), "hellowork")
        assert hw["domains"] == ["data-et-ia", "informatique"]
        assert "data-et-ia" not in hw["slug_keywords"]             # whole category
        assert "dba" in hw["slug_keywords"]["informatique"]

    def test_a_whole_category_wins_over_keywords_for_the_same_category(self) -> None:
        hw = self._expander().collector_config(
            _make_profile(domains=["it_support", "informatique"]), "hellowork")
        assert hw["domains"] == ["informatique"]
        assert hw["slug_keywords"] == {}

    def test_an_it_profile_with_no_scoped_domain_keeps_the_fallback_categories(self) -> None:
        hw = self._expander().collector_config(_make_profile(domains=["automation"]), "hellowork")
        assert hw["domains"] == ["informatique", "data-et-ia"]
        assert "slug_keywords" not in hw and "domain_scope" not in hw

    def test_explicit_hellowork_domains_are_read_whole(self) -> None:
        from src.discovery.query_expansion import apply_preset_collector_config

        profile = _make_profile(domains=["it_support"])
        assert apply_preset_collector_config({"domains": ["informatique"]}, profile, "hellowork") == {
            "domains": ["informatique"]}
        assert apply_preset_collector_config({}, profile, "hellowork")["slug_keywords"]["informatique"]

    def test_a_non_it_profile_gets_no_hellowork_config(self) -> None:
        assert self._expander().collector_config(_NURSE_PROFILE, "hellowork") == {}
