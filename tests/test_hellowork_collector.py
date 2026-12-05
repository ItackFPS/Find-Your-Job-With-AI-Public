"""Tests for the HelloWork collector (role-listing pages + JSON-LD job pages)."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx

from src.collectors.hellowork import HelloWorkCollector
from src.collectors.registry import CollectorRegistry


def _html_response(html: str, status_code: int = 200) -> MagicMock:
    mock = MagicMock(spec=httpx.Response)
    mock.status_code = status_code
    mock.text = html
    mock.raise_for_status = MagicMock()
    return mock


def _listing_html(job_urls: list[str]) -> str:
    itemlist = {
        "@type": "ItemList",
        "itemListElement": [
            {"@type": "ListItem", "url": url, "position": i + 1}
            for i, url in enumerate(job_urls)
        ],
    }
    return f'<html><script type="application/ld+json">{json.dumps(itemlist)}</script></html>'


def _domain_index_html(metier_slugs: list[str]) -> str:
    links = "".join(
        f'<a href="/fr-fr/emploi/index-metier_{s}.html">x</a>'
        f'<a href="/fr-fr/emploi/metier_{s}.html">y</a>'
        for s in metier_slugs
    )
    return f"<html><body>{links}</body></html>"


def _detail_html(title: str = "Développeur Python", company: str = "Acme") -> str:
    ld = {
        "@type": "JobPosting",
        "title": title,
        "description": "<p>Job description</p>",
        "datePosted": "2026-09-01T00:00:00Z",
        "employmentType": "FULL_TIME",
        "hiringOrganization": {"@type": "Organization", "name": company},
        "jobLocation": {
            "@type": "Place",
            "address": {
                "@type": "PostalAddress",
                "addressLocality": "Paris",
                "addressCountry": "FR",
                "postalCode": "75000",
            },
        },
    }
    return f'<html><script type="application/ld+json">{json.dumps(ld)}</script></html>'


def _encoded(html: str) -> str:
    """The script type as HelloWork serves it since 2026-10: the "+" HTML-entity encoded."""
    return html.replace('type="application/ld+json"', 'type="application/ld&#x2B;json"')


class TestPageFormat:
    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_entity_encoded_jsonld_pages_are_collected(self, _mock_rl: MagicMock) -> None:
        job_url = "https://www.hellowork.com/fr-fr/emplois/83072305.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[_html_response(_encoded(_listing_html([job_url]))),
                         _html_response(_encoded(_detail_html()))],
        ):
            result = HelloWorkCollector(config={"metier_slugs": ["developpeur"]}).collect()
        assert result.errors == []
        assert [j["source_job_id"] for j in result.jobs] == ["83072305"]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_listing_pages_it_cannot_read_are_reported_not_silent(self, _mock_rl: MagicMock) -> None:
        unreadable = _html_response('<html><script type="text/x-unknown">{}</script></html>')
        empty = _html_response(_listing_html([]))           # a real "no jobs for this role" page
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[unreadable, unreadable, empty],
        ):
            result = HelloWorkCollector(config={"metier_slugs": ["a", "b", "c"]}).collect()
        assert result.jobs == []
        assert len(result.errors) == 1
        assert "2 listing page(s) carried no ItemList JSON-LD" in result.errors[0]


class TestRegistry:
    def test_hellowork_registered(self) -> None:
        assert "hellowork" in CollectorRegistry().list_collectors()


class TestHelloWorkCollector:
    def test_no_metier_slugs_configured(self) -> None:
        result = HelloWorkCollector(config={}).collect()
        assert result.jobs == []
        assert len(result.errors) == 1

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_successful_collection(self, _mock_rl: MagicMock) -> None:
        job_url = "https://www.hellowork.com/fr-fr/emplois/83072305.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[_html_response(_listing_html([job_url])), _html_response(_detail_html())],
        ):
            result = HelloWorkCollector(config={"metier_slugs": ["developpeur"]}).collect()

        assert result.source_name == "hellowork"
        assert result.errors == []
        assert len(result.jobs) == 1
        job = result.jobs[0]
        assert job["title"] == "Développeur Python"
        assert job["company"] == "Acme"
        assert job["source_job_id"] == "83072305"
        assert job["canonical_url"] == job_url

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_empty_listing(self, _mock_rl: MagicMock) -> None:
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            return_value=_html_response(_listing_html([])),
        ):
            result = HelloWorkCollector(config={"metier_slugs": ["devops"]}).collect()
        assert result.jobs == []
        assert result.errors == []

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_listing_failure_recorded_others_continue(self, _mock_rl: MagicMock) -> None:
        job_url = "https://www.hellowork.com/fr-fr/emplois/1.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[
                RuntimeError("HTTP 500"),
                _html_response(_listing_html([job_url])),
                _html_response(_detail_html()),
            ],
        ):
            result = HelloWorkCollector(
                config={"metier_slugs": ["broken-slug", "developpeur"]}
            ).collect()
        assert len(result.jobs) == 1
        assert len(result.errors) == 1
        assert "broken-slug" in result.errors[0]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_detail_page_failure_recorded(self, _mock_rl: MagicMock) -> None:
        job_url = "https://www.hellowork.com/fr-fr/emplois/2.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[_html_response(_listing_html([job_url])), RuntimeError("timeout")],
        ):
            result = HelloWorkCollector(config={"metier_slugs": ["developpeur"]}).collect()
        assert result.jobs == []
        assert any("timeout" in e for e in result.errors)

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_no_jobposting_ld_on_detail_page_skipped_and_counted(self, _mock_rl: MagicMock) -> None:
        """A page without JobPosting (a republished France Travail offer) is skipped, counted (#307)."""
        urls = ["https://www.hellowork.com/fr-fr/emplois/3.html", "https://www.hellowork.com/fr-fr/emplois/4.html"]
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[_html_response(_listing_html(urls)), _html_response("<html></html>"),
                         _html_response(_detail_html())],
        ):
            result = HelloWorkCollector(config={"metier_slugs": ["developpeur"]}).collect()
        assert len(result.jobs) == 1
        assert result.errors == []
        assert result.metadata["jobposting_missing"] == 1
        assert result.metadata["job_urls_found"] == 2

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_listed_offers_none_readable_is_an_error_not_a_silent_zero(self, _mock_rl: MagicMock) -> None:
        """#307: pages answered and listed offers, but none could be read: reported, never "0 found"."""
        job_url = "https://www.hellowork.com/fr-fr/emplois/3.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[_html_response(_listing_html([job_url])), _html_response("<html></html>")],
        ):
            result = HelloWorkCollector(config={"metier_slugs": ["developpeur"]}).collect()
        assert result.jobs == []
        assert len(result.errors) == 1
        assert "1 job URL(s) were listed but no offer could be read" in result.errors[0]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_region_facet_pages_are_read_after_the_metier_page(self, _mock_rl: MagicMock) -> None:
        """#307: each region facet page adds its own offers; ids already seen are not fetched again."""
        base = "https://www.hellowork.com/fr-fr/emplois/"
        fetched: list[str] = []
        pages = {
            "https://www.hellowork.com/fr-fr/emploi/metier_comptable.html": [base + "1.html", base + "2.html"],
            "https://www.hellowork.com/fr-fr/emploi/metier_comptable-region_bretagne.html": [base + "2.html",
                                                                                           base + "3.html"],
            "https://www.hellowork.com/fr-fr/emploi/metier_comptable-region_corse.html": [base + "4.html"],
        }

        def fetch(url: str, **_kw):
            fetched.append(url)
            if url in pages:
                return _html_response(_listing_html(pages[url]))
            return _html_response(_detail_html(title=url[-6:]))

        with patch("src.collectors.hellowork.HelloWorkCollector._fetch_with_retry", side_effect=fetch):
            done: list[tuple[str, int]] = []
            result = HelloWorkCollector(config={
                "metier_slugs": ["comptable"], "regions": ["bretagne", "corse", "not-a-region"],
                "max_jobs_per_slug": 5}).collect(on_slug_done=lambda slug, jobs: done.append((slug, len(jobs))))
        assert sorted(j["source_job_id"] for j in result.jobs) == ["1", "2", "3", "4"]
        assert fetched.count(base + "2.html") == 1
        assert result.metadata["regions"] == ["bretagne", "corse"]       # unknown slug dropped
        assert done == [("comptable", 4)]                                # one checkpoint unit per metier
        assert result.errors == []

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_a_failed_region_page_is_reported_and_the_metier_still_completes(self, _mock_rl: MagicMock) -> None:
        base = "https://www.hellowork.com/fr-fr/emplois/"

        def fetch(url: str, **_kw):
            if url.endswith("metier_comptable.html"):
                return _html_response(_listing_html([base + "1.html"]))
            if "region_" in url:
                raise RuntimeError("HTTP 500")
            return _html_response(_detail_html())

        with patch("src.collectors.hellowork.HelloWorkCollector._fetch_with_retry", side_effect=fetch):
            done: list[str] = []
            result = HelloWorkCollector(config={"metier_slugs": ["comptable"], "regions": ["bretagne"]}).collect(
                on_slug_done=lambda slug, jobs: done.append(slug))
        assert len(result.jobs) == 1 and done == ["comptable"]
        assert result.errors == ["HelloWork: failed to list jobs for metier 'comptable' in region 'bretagne': HTTP 500"]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_a_missing_region_page_is_not_an_error(self, _mock_rl: MagicMock) -> None:
        """#346: HelloWork answers 410 Gone for a metier with no offers in a region."""
        base = "https://www.hellowork.com/fr-fr/emplois/"

        def fetch(url: str, **_kw):
            if url.endswith("metier_comptable.html"):
                return _html_response(_listing_html([base + "1.html"]))
            if "region_" in url:
                request = httpx.Request("GET", url)
                raise httpx.HTTPStatusError("410 Gone", request=request,
                                            response=httpx.Response(410, request=request))
            return _html_response(_detail_html())

        with patch("src.collectors.hellowork.HelloWorkCollector._fetch_with_retry", side_effect=fetch):
            done: list[str] = []
            result = HelloWorkCollector(config={"metier_slugs": ["comptable"], "regions": ["bretagne"]}).collect(
                on_slug_done=lambda slug, jobs: done.append(slug))
        assert len(result.jobs) == 1 and done == ["comptable"]
        assert result.errors == []

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_max_jobs_per_slug_bounds_detail_fetches(self, _mock_rl: MagicMock) -> None:
        """The wide domain-taxonomy case keeps max_jobs_per_slug per listing page (bounded run)."""
        urls = [f"https://www.hellowork.com/fr-fr/emplois/{i}.html" for i in range(5)]
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[_html_response(_domain_index_html(["developpeur"])),
                         _html_response(_listing_html(urls))] + [_html_response(_detail_html())] * 2,
        ) as mock_fetch:
            result = HelloWorkCollector(
                config={"domains": ["informatique"], "max_jobs_per_slug": 2}
            ).collect()
        assert len(result.jobs) == 2
        assert mock_fetch.call_count == 4  # 1 domain index + 1 listing + 2 detail
        assert result.metadata["per_listing_cap"] == 2 and result.metadata["detail_budget"] is None

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_duplicate_job_ids_across_slugs_deduplicated(self, _mock_rl: MagicMock) -> None:
        job_url = "https://www.hellowork.com/fr-fr/emplois/42.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[
                _html_response(_listing_html([job_url])),
                _html_response(_detail_html()),
                _html_response(_listing_html([job_url])),
            ],
        ):
            result = HelloWorkCollector(
                config={"metier_slugs": ["developpeur", "devops"]}
            ).collect()
        assert len(result.jobs) == 1


class TestDepthWithoutDomains:
    """#322: a profile with few metier slugs (no domain taxonomy) reads whole listing pages."""

    RECORDED = Path(__file__).parent / "fixtures" / "hellowork_listing_infirmier.html"

    def _run(self, config: dict, listing: dict[str, list[str]] | None = None,
             no_jobposting: set[str] = frozenset()) -> tuple[object, list[str]]:  # noqa: B006
        fetched: list[str] = []
        recorded = self.RECORDED.read_text(encoding="utf-8")

        def fetch(url: str, **_kw):
            fetched.append(url)
            if "/emploi/metier_" in url:
                return _html_response(recorded if listing is None else _listing_html(listing.get(url, [])))
            if url in no_jobposting:
                return _html_response("<html></html>")   # a republished France Travail offer
            return _html_response(_detail_html(title=url[-13:]))

        with patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit"), \
                patch("src.collectors.hellowork.HelloWorkCollector._fetch_with_retry", side_effect=fetch):
            return HelloWorkCollector(config={"max_jobs_per_slug": 3, **config}).collect(), fetched

    def test_every_offer_of_a_recorded_20_offer_listing_page_is_read(self) -> None:
        from src.collectors.hellowork import extract_itemlist_urls

        listed = extract_itemlist_urls(self.RECORDED.read_text(encoding="utf-8"))
        assert len(listed) == 20
        result, fetched = self._run({"metier_slugs": ["infirmier"]})
        assert len(result.jobs) == 20 and result.errors == []
        assert fetched[1:] == listed                                   # each listed offer, once
        assert result.metadata["detail_pages_requested"] == 20 and result.metadata["detail_budget"] == 150

    def test_the_run_budget_is_shared_across_listing_pages_and_never_exceeded(self) -> None:
        base = "https://www.hellowork.com/fr-fr/emplois/"
        slugs = ["a", "b", "c", "d"]
        listing = {f"https://www.hellowork.com/fr-fr/emploi/metier_{s}.html":
                   [f"{base}{n}{i:02d}.html" for i in range(20)] for n, s in enumerate(slugs, start=1)}
        result, fetched = self._run({"metier_slugs": slugs, "max_detail_pages": 30}, listing)
        details = [u for u in fetched if "/emplois/" in u]
        assert result.metadata["per_listing_cap"] == 7                 # 30 // 4 listing pages
        assert len(details) == 28 == result.metadata["detail_pages_requested"]   # 7 x 4, within 30
        assert {u[len(base)] for u in details} == {"1", "2", "3", "4"}  # every slug got its share

    def test_the_budget_stops_the_run_when_the_floor_of_three_per_page_would_exceed_it(self) -> None:
        base = "https://www.hellowork.com/fr-fr/emplois/"
        slugs = [f"m{n:02d}" for n in range(20)]
        listing = {f"https://www.hellowork.com/fr-fr/emploi/metier_{s}.html":
                   [f"{base}{n:02d}{i:02d}.html" for i in range(20)] for n, s in enumerate(slugs)}
        result, fetched = self._run({"metier_slugs": slugs, "max_detail_pages": 30}, listing)
        assert result.metadata["per_listing_cap"] == 3                 # 30 // 20 = 1, floored at 3
        assert result.metadata["detail_pages_requested"] == 30         # the budget, never more
        assert sum("/emploi/metier_" in u for u in fetched) == 10      # later listing pages not fetched

    def test_offer_pages_without_jobposting_count_against_the_budget_not_as_failures(self) -> None:
        from src.collectors.hellowork import extract_itemlist_urls

        listed = extract_itemlist_urls(self.RECORDED.read_text(encoding="utf-8"))
        result, _ = self._run({"metier_slugs": ["infirmier"]}, no_jobposting=set(listed[:5]))
        assert len(result.jobs) == 15 and result.errors == []
        assert result.metadata["jobposting_missing"] == 5
        assert result.metadata["detail_pages_requested"] == 20


class TestDomainTaxonomyDiscovery:
    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_domain_expands_to_metier_slugs(self, _mock_rl: MagicMock) -> None:
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            return_value=_html_response(_domain_index_html(["developpeur", "devops"])),
        ) as mock_fetch:
            slugs, errors = HelloWorkCollector(config={"domains": ["informatique"]})._resolve_metier_slugs()
        assert slugs == ["developpeur", "devops"]
        assert errors == []
        mock_fetch.assert_called_once()
        assert "index-domaine_informatique.html" in mock_fetch.call_args[0][0]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_index_metier_links_excluded(self, _mock_rl: MagicMock) -> None:
        # _domain_index_html emits both index-metier_x and metier_x links per slug;
        # only the latter (job listing pages) should be picked up.
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            return_value=_html_response(_domain_index_html(["developpeur"])),
        ):
            slugs, _ = HelloWorkCollector(config={"domains": ["informatique"]})._resolve_metier_slugs()
        assert slugs == ["developpeur"]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_multiple_domains_deduplicated_and_merged(self, _mock_rl: MagicMock) -> None:
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[
                _html_response(_domain_index_html(["developpeur", "devops"])),
                _html_response(_domain_index_html(["data-analyst", "devops"])),  # devops overlaps
            ],
        ):
            slugs, errors = HelloWorkCollector(
                config={"domains": ["informatique", "data-et-ia"], "metier_slugs": ["scrum-master"]}
            )._resolve_metier_slugs()
        assert slugs == ["developpeur", "devops", "data-analyst", "scrum-master"]
        assert errors == []

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_domain_fetch_failure_recorded_other_domains_continue(self, _mock_rl: MagicMock) -> None:
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[RuntimeError("HTTP 500"), _html_response(_domain_index_html(["data-analyst"]))],
        ):
            slugs, errors = HelloWorkCollector(
                config={"domains": ["broken-domain", "data-et-ia"]}
            )._resolve_metier_slugs()
        assert slugs == ["data-analyst"]
        assert len(errors) == 1
        assert "broken-domain" in errors[0]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_slug_keywords_keep_only_matching_categories_of_a_domain(self, _mock_rl: MagicMock) -> None:
        taxonomy = ["technicien-support-informatique", "developpeur-java", "administrateur-systeme", "chef-de-projet"]
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            return_value=_html_response(_domain_index_html(taxonomy)),
        ):
            slugs, errors = HelloWorkCollector(
                config={
                    "domains": ["informatique"],
                    "slug_keywords": {"informatique": ["support", "administrateur-systeme"]},
                    "metier_slugs": ["developpeur-web"],
                }
            )._resolve_metier_slugs()
        # Explicit metier_slugs are never filtered; only the taxonomy is.
        assert slugs == ["technicien-support-informatique", "administrateur-systeme", "developpeur-web"]
        assert errors == []

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_a_domain_without_slug_keywords_is_read_whole(self, _mock_rl: MagicMock) -> None:
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[
                _html_response(_domain_index_html(["technicien-support-informatique", "developpeur"])),
                _html_response(_domain_index_html(["data-analyst", "data-engineer"])),
            ],
        ):
            slugs, _ = HelloWorkCollector(
                config={"domains": ["informatique", "data-et-ia"], "slug_keywords": {"informatique": ["support"]}}
            )._resolve_metier_slugs()
        assert slugs == ["technicien-support-informatique", "data-analyst", "data-engineer"]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_full_collection_using_domains(self, _mock_rl: MagicMock) -> None:
        job_url = "https://www.hellowork.com/fr-fr/emplois/999.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[
                _html_response(_domain_index_html(["developpeur"])),
                _html_response(_listing_html([job_url])),
                _html_response(_detail_html()),
            ],
        ):
            result = HelloWorkCollector(config={"domains": ["informatique"]}).collect()
        assert result.errors == []
        assert len(result.jobs) == 1
        assert result.jobs[0]["source_job_id"] == "999"

    def test_no_domains_and_no_metier_slugs_is_an_error(self) -> None:
        result = HelloWorkCollector(config={}).collect()
        assert result.jobs == []
        assert len(result.errors) == 1


class TestResumableCheckpointHooks:
    """Tests for collect()'s skip_slugs/on_slug_done params — the mechanism
    src/hellowork/scanner.py uses to persist a per-slug checkpoint and skip
    already-completed slugs on a resumed scan (see that module's docstring).
    """

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_skip_slugs_are_never_fetched(self, _mock_rl: MagicMock) -> None:
        job_url = "https://www.hellowork.com/fr-fr/emplois/1.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[_html_response(_listing_html([job_url])), _html_response(_detail_html())],
        ) as mock_fetch:
            result = HelloWorkCollector(
                config={"metier_slugs": ["already-done", "developpeur"]}
            ).collect(skip_slugs={"already-done"})

        # Only "developpeur"'s listing + 1 detail page were fetched — the
        # skipped slug's listing page was never requested at all.
        assert mock_fetch.call_count == 2
        fetched_urls = [call.args[0] for call in mock_fetch.call_args_list]
        assert not any("already-done" in u for u in fetched_urls)
        assert len(result.jobs) == 1

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_on_slug_done_called_once_per_processed_slug_with_its_jobs(self, _mock_rl: MagicMock) -> None:
        url_a = "https://www.hellowork.com/fr-fr/emplois/1.html"
        url_b = "https://www.hellowork.com/fr-fr/emplois/2.html"
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[
                _html_response(_listing_html([url_a])),
                _html_response(_detail_html(title="A")),
                _html_response(_listing_html([url_b])),
                _html_response(_detail_html(title="B")),
            ],
        ):
            calls: list[tuple[str, list]] = []
            HelloWorkCollector(config={"metier_slugs": ["dev-a", "dev-b"]}).collect(
                on_slug_done=lambda slug, jobs: calls.append((slug, jobs))
            )

        assert [c[0] for c in calls] == ["dev-a", "dev-b"]
        assert len(calls[0][1]) == 1 and calls[0][1][0]["title"] == "A"
        assert len(calls[1][1]) == 1 and calls[1][1][0]["title"] == "B"

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_on_slug_done_called_even_when_slug_yields_zero_jobs(self, _mock_rl: MagicMock) -> None:
        """A slug whose listing succeeds but whose jobs are all
        skipped/failed (e.g. no JobPosting JSON-LD) is still fully attempted
        and must be checked off — otherwise a resume would retry it forever
        even though there was nothing wrong with processing it."""
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            return_value=_html_response(_listing_html([])),
        ):
            calls: list[tuple[str, list]] = []
            HelloWorkCollector(config={"metier_slugs": ["empty-slug"]}).collect(
                on_slug_done=lambda slug, jobs: calls.append((slug, jobs))
            )

        assert calls == [("empty-slug", [])]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_on_slug_done_not_called_for_a_skipped_slug(self, _mock_rl: MagicMock) -> None:
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            return_value=_html_response(_listing_html([])),
        ):
            calls: list[str] = []
            HelloWorkCollector(config={"metier_slugs": ["done-already", "todo"]}).collect(
                on_slug_done=lambda slug, jobs: calls.append(slug),
                skip_slugs={"done-already"},
            )

        assert calls == ["todo"]

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_listing_failure_does_not_trigger_on_slug_done(self, _mock_rl: MagicMock) -> None:
        """A slug whose listing page fails to fetch was NOT fully attempted
        — it must not be checked off, so a resume retries it."""
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=RuntimeError("HTTP 500"),
        ):
            calls: list[str] = []
            HelloWorkCollector(config={"metier_slugs": ["broken"]}).collect(
                on_slug_done=lambda slug, jobs: calls.append(slug)
            )

        assert calls == []

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_unreadable_listing_does_not_trigger_on_slug_done(self, _mock_rl: MagicMock) -> None:
        """A listing page without an ItemList (changed page format) was not
        read, unlike an empty list: it must not be checked off, or a resumed
        scan would skip that role for good (the 2026-10 HelloWork format
        change left every role checked off with 0 jobs)."""
        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[_html_response("<html><body>new layout</body></html>"),
                         _html_response(_listing_html([]))],
        ):
            calls: list[str] = []
            result = HelloWorkCollector(config={"metier_slugs": ["unreadable", "empty"]}).collect(
                on_slug_done=lambda slug, jobs: calls.append(slug)
            )

        assert calls == ["empty"]
        assert "1 listing page(s) carried no ItemList JSON-LD" in result.errors[0]


class TestGracefulShutdown:
    """Regression coverage for shutdown_event (first written for the since
    removed LinkedIn scanner): lifecycle semantics -- checked between units of work, never marks a
    partially-fetched unit as done, never touches checkpoint save/load
    itself. Here the checkpointed unit is a metier slug, not a page, so a
    mid-slug stop cannot report partial credit for that slug (on_slug_done
    is simply not called) -- the next scan re-fetches it in full, which is
    safe/idempotent (insert_job() dedups) and exactly matches how a caught
    per-slug error already behaves (see test_listing_failure_does_not_
    trigger_on_slug_done above)."""

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_shutdown_before_first_slug_stops_without_fetching(self, _mock_rl: MagicMock) -> None:
        event = threading.Event()
        event.set()

        with patch("src.collectors.hellowork.HelloWorkCollector._fetch_with_retry") as mock_fetch:
            calls: list[str] = []
            result = HelloWorkCollector(config={"metier_slugs": ["dev-a", "dev-b"]}).collect(
                on_slug_done=lambda slug, jobs: calls.append(slug),
                shutdown_event=event,
            )

        mock_fetch.assert_not_called()
        assert calls == []
        assert result.jobs == []

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_shutdown_between_slugs_stops_before_next_slug_completed_one_preserved(
        self, _mock_rl: MagicMock
    ) -> None:
        event = threading.Event()
        url_a = "https://www.hellowork.com/fr-fr/emplois/1.html"

        calls: list[str] = []

        def on_slug_done(slug, jobs):
            calls.append(slug)
            # Simulate the backend shutdown handler firing right after
            # slug-a's checkpoint was saved (the real save happens in
            # HelloWorkScanner._stage_slug, called from this same callback).
            event.set()

        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry",
            side_effect=[
                _html_response(_listing_html([url_a])),
                _html_response(_detail_html(title="A")),
            ],
        ) as mock_fetch:
            HelloWorkCollector(config={"metier_slugs": ["dev-a", "dev-b"]}).collect(
                on_slug_done=on_slug_done, shutdown_event=event,
            )

        assert calls == ["dev-a"]  # dev-b never started
        assert mock_fetch.call_count == 2  # dev-a's listing + one detail page only

    @patch("src.collectors.hellowork.HelloWorkCollector._enforce_rate_limit")
    def test_shutdown_mid_slug_stops_before_next_job_and_slug_not_marked_done(
        self, _mock_rl: MagicMock
    ) -> None:
        event = threading.Event()
        url_a = "https://www.hellowork.com/fr-fr/emplois/1.html"
        url_b = "https://www.hellowork.com/fr-fr/emplois/2.html"

        fetch_count = 0

        def fake_fetch(url, headers=None):
            nonlocal fetch_count
            fetch_count += 1
            if url.endswith("emploi/metier_dev-a.html"):
                return _html_response(_listing_html([url_a, url_b]))
            if url == url_a:
                event.set()  # shutdown requested right after the 1st job fetch
                return _html_response(_detail_html(title="A"))
            raise AssertionError(f"must not fetch {url} after shutdown was requested")

        with patch(
            "src.collectors.hellowork.HelloWorkCollector._fetch_with_retry", side_effect=fake_fetch,
        ):
            calls: list[str] = []
            HelloWorkCollector(config={"metier_slugs": ["dev-a", "dev-b"]}).collect(
                on_slug_done=lambda slug, jobs: calls.append(slug), shutdown_event=event,
            )

        # dev-a was interrupted mid-slug -- must NOT be checked off (or its
        # partial jobs staged), and dev-b must never have started.
        assert calls == []
        assert fetch_count == 2  # listing + job A's detail page only, not job B


def test_slug_keywords_match_at_word_boundaries_only() -> None:
    from src.collectors.hellowork import slug_matches_keywords

    assert slug_matches_keywords("technicien-support-informatique", ["support"])
    assert slug_matches_keywords("support-engineer", ["support"])
    assert slug_matches_keywords("technicien-reseau-informatique", ["reseau"])
    # A keyword only matches at the start of a slug word, never inside one.
    assert not slug_matches_keywords("chef-de-projet-contest", ["test"])
    assert not slug_matches_keywords("developpeur-java", ["support", "reseau"])
    assert not slug_matches_keywords("developpeur-java", [])


def test_regions_for_departments_maps_insee_regions_to_hellowork_slugs() -> None:
    """#307: the scanner reads the regions of the profile's search area."""
    from src.collectors.hellowork import HELLOWORK_REGION_SLUGS, regions_for_departments

    assert regions_for_departments(["63", "03", "42", "23", "2A", "971"]) == [
        "auvergne-rhone-alpes", "nouvelle-aquitaine", "corse"]          # 971: no metropolitan slug
    assert len(set(HELLOWORK_REGION_SLUGS.values())) == 13


def test_profile_terms_become_metier_slugs() -> None:
    """#307: a line of work without a preset gives HelloWork its own terms as metier slugs."""
    from src.collectors.hellowork import metier_slugs_for_terms

    assert metier_slugs_for_terms(["Aide-soignant", "infirmier", "Chauffeur poids lourd", "Électricien",
                                   "infirmier", "  "]) == [
        "aide-soignant", "infirmier", "chauffeur-poids-lourd", "electricien"]
