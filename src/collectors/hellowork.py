"""HelloWork collector.

HelloWork has no public API or feed (robots.txt disallows /api/ and /rss/,
verified 2026-09-05), so discovery uses the site's own role ("metier")
listing pages, which are allowed by robots.txt and embed a schema.org/
ItemList JSON-LD block listing direct job-detail URLs. Job-detail pages
(/fr-fr/emplois/{id}.html) are also allowed and embed a full schema.org/
JobPosting JSON-LD block. No browser/JS rendering is required -- both page
types are plain server-rendered HTML, verified live via a bare httpx GET.

robots.txt (www.hellowork.com, verified 2026-09-05):
  Disallowed: /api/, /rss/, /emploi/recherche.html, /emplois/candidature.html,
              /emplois/ext/, /emplois/token/, /cv/, /compte/, and others.
  Allowed:    /emploi/metier_{slug}.html    (role listing pages -- discovery)
              /emploi/domaine_{slug}.html   (domain listing pages)
              /emploi/index-domaine_{slug}.html (per-domain metier taxonomy index)
              /emplois/{id}.html            (job detail pages -- extraction)
  Sitemap (horizon.xml) independently returns HTTP 403 to plain HTTP clients;
  unused here since the role/domain pages already provide a robots.txt-
  compliant discovery path.

TAXONOMY-DRIVEN DISCOVERY (verified live 2026-09-05):
  HelloWork publishes a stable, enumerable taxonomy: each domain has an
  index page (/fr-fr/emploi/index-domaine_{domain}.html) listing every
  "metier" (role) slug under that domain as plain <a href> links -- e.g.
  index-domaine_informatique.html lists ~230 IT role slugs (developpeur,
  developpeur-python, administrateur-reseau, ingenieur-securite-informatique,
  devops, dba, ...), and index-domaine_data-et-ia.html lists ~90 data/AI
  role slugs (data-analyst, data-engineer, data-scientist, machine-learning-
  engineer, ...). Configuring `domains` (rather than hand-listing individual
  metier slugs) lets the collector discover this full, current role list at
  runtime -- it stays correct as HelloWork adds/renames roles, and keeps
  configuration to a couple of domain names instead of scattering dozens of
  hard-coded slugs. Explicit `metier_slugs` entries (if any) are still
  merged in, e.g. to add a role from a domain not otherwise configured.

  A parallel "mot-cle" (keyword) taxonomy also exists (index-mot-cle.html)
  but was inspected and found to be a modifier axis (teletravail, cadre,
  senior, sans-diplome, fonction-publique, ...), not a role taxonomy --
  the one IT-relevant keyword found (securite-informatique) already has
  direct role-level coverage in the informatique domain's metier list
  (ingenieur-securite-informatique, consultant-securite-informatique,
  responsable-securite-informatique), so it is not used here.

Coverage ceiling (verified live 2026-09-05): each metier listing page's
ItemList JSON-LD exposes exactly 20 jobs -- there is no robots.txt-compliant
way to see more. robots.txt has a blanket "Disallow: /*?" for the general
user-agent, so any query-string pagination (the site's own "load more"
mechanism, if any) is off-limits; no path-based pagination scheme (e.g.
metier_developpeur_2.html) exists either. So breadth comes from the number
of distinct metier pages queried, not from paging any single one of them.

No bulk/list endpoint exists either: the metier listing page's ItemList
JSON-LD carries only job URLs (no title/company/etc.), and the interactive
job cards on that page are populated client-side from an endpoint under
/api/, which robots.txt disallows -- confirmed by inspecting the listing
page's raw HTML for an embedded data payload (Next.js/Nuxt-style hydration
JSON or similar) and finding none. So, unlike an API-backed collector
(e.g. Indeed's, which pages 100 jobs per call), there is no way to avoid
one HTTP request per job here; total request volume is strictly
`metier_pages + metier_pages * max_jobs_per_slug`.

Strategy: resolve the full metier-slug list (domain taxonomy expansion +
any explicit slugs), then for each slug fetch the role listing page,
extract job-detail URLs from its ItemList JSON-LD, then fetch each detail
page (bounded by max_jobs_per_slug and the optional global max_jobs) and
parse its JobPosting JSON-LD. Duplicate job IDs across slugs (observed to
be rare live -- HelloWork appears to assign each posting one primary
metier) are only fetched once, via an in-run seen_ids set; the pipeline's
own deduplication is the second, authoritative safety net.

Given the one-request-per-job floor, `max_jobs_per_slug` defaults low (3)
so that expanding `domains` to the full ~430-slug taxonomy stays a ~30
minute run (measured: 53 slugs / 147 jobs / 0 errors in 214.5s at
max_jobs_per_slug=3, rate_limit_delay=1.0s -- linear scaling puts the full
taxonomy at roughly 29 minutes) rather than the ~2.5 hours it would take
at the previously-tried max_jobs_per_slug=8 / rate_limit_delay=2.0s.
Breadth (roles touched) matters more than depth (jobs per role) for
discovery, and depth can be raised later if the runtime budget allows.

Depth without a domain taxonomy (#322): a line of work with no HelloWork domain (nurse,
accountant, ...) reads only a few metier slugs, so breadth is no longer the limit and 3 offers out
of the ~20 listed per page left most of them unread. With no `domains`, the run instead shares a
detail-page budget (`max_detail_pages`, default 150, i.e. about 3 minutes at 1 s per request)
across its listing pages: each page reads up to budget / listing pages offers, never fewer than
`max_jobs_per_slug`, which is every listed offer when there are few pages. Every detail request
(a republished France Travail offer without JobPosting included) counts against the budget. The
domain-taxonomy case keeps `max_jobs_per_slug` per listing page, as measured above.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable
from typing import Any

import httpx

from src.collectors._jsonld import (
    extract_itemlist_urls,
    extract_jobposting_ld,
    has_itemlist,
    map_jobposting_ld_to_raw,
)
from src.collectors.base import BaseCollector, CollectorResult, RatePolicy, RecordedFixture
from src.scan_control import RateLimited

logger = logging.getLogger(__name__)

_REFUSED_STATUS_CODES = (401, 403)  # the site answers, and says no

_BASE_URL = "https://www.hellowork.com"
_METIER_URL = _BASE_URL + "/fr-fr/emploi/metier_{slug}.html"
# A metier's region facet page (#307): robots-allowed (no query string), same ItemList JSON-LD,
# 20 other offers of that metier in the region (2026-11-24: 14-20 new per region page).
_METIER_REGION_URL = _BASE_URL + "/fr-fr/emploi/metier_{slug}-region_{region}.html"
# HelloWork's region slugs by INSEE region code (2016 regions), all 13 checked live 2026-11-24.
HELLOWORK_REGION_SLUGS: dict[str, str] = {
    "11": "ile-de-france", "84": "auvergne-rhone-alpes", "32": "hauts-de-france",
    "93": "provence-alpes-cote-d-azur", "75": "nouvelle-aquitaine", "76": "occitanie",
    "44": "grand-est", "53": "bretagne", "28": "normandie", "52": "pays-de-la-loire",
    "24": "centre-val-de-loire", "27": "bourgogne-franche-comte", "94": "corse",
}
_DOMAIN_INDEX_URL = _BASE_URL + "/fr-fr/emploi/index-domaine_{domain}.html"
_HEADERS = {
    "Accept": "text/html",
    "User-Agent": "Mozilla/5.0 (compatible; job-aggregator/1.0)",
}

_JOB_ID_RE = re.compile(r"/emplois/([A-Za-z0-9]+)\.html")
# Matches metier role-listing links (not the paired "index-metier_..." pages,
# which describe/paginate a single metier rather than listing jobs).
_METIER_SLUG_RE = re.compile(r'href="/fr-fr/emploi/metier_([a-z0-9-]+)\.html"')
_FIXTURE_URL = _BASE_URL + "/fr-fr/emplois/00000001.html"


def regions_for_departments(codes: list[str]) -> list[str]:
    """HelloWork region slugs of these départements, in first-seen order (#307)."""
    from src.geo.places import department_place

    slugs: list[str] = []
    for code in codes:
        place = department_place(str(code))
        slug = HELLOWORK_REGION_SLUGS.get(place.region or "") if place else None
        if slug and slug not in slugs:
            slugs.append(slug)
    return slugs


def metier_slugs_for_terms(terms: list[str]) -> list[str]:
    """HelloWork metier slugs spelled from profile terms ("Aide-soignant" -> "aide-soignant").

    HelloWork's slugs are the lower-case, unaccented metier names joined by hyphens (checked
    2026-11-24: infirmier, aide-soignant, comptable, commercial, chauffeur-poids-lourd). A term
    with no such page answers 404, which the collector reports for that slug only.
    """
    import unicodedata

    slugs: list[str] = []
    for term in terms:
        plain = unicodedata.normalize("NFKD", str(term)).encode("ascii", "ignore").decode().lower()
        slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
        if slug and slug not in slugs:
            slugs.append(slug)
    return slugs


def slug_matches_keywords(slug: str, keywords: list[str]) -> bool:
    """True when one of ``keywords`` starts a word of the metier slug (#346).

    Words are the hyphen-separated parts of the slug; a keyword may span several words
    ("poste-de-travail") and matches their start ("systeme" matches "administrateur-systemes",
    "reseau" matches "reseaux"), never the middle of a word ("web" does not match "dweb").
    """
    padded = f"-{slug}"
    return any(f"-{kw.strip('-')}" in padded for kw in keywords if kw.strip("-"))


def parse_job_page(html: str, job_url: str = _FIXTURE_URL) -> list[dict[str, Any]]:
    """The offer on one job page (its JobPosting JSON-LD), as raw dicts; [] when absent."""
    ld = extract_jobposting_ld(html)
    if not ld:
        return []
    job_id = _JOB_ID_RE.search(job_url)
    return [map_jobposting_ld_to_raw(ld, job_url, job_id.group(1) if job_id else None)]


# Detail pages one run may request when the profile has no HelloWork domain (#322): ~3 min at 1 s.
DEFAULT_MAX_DETAIL_PAGES = 150


class HelloWorkCollector(BaseCollector):
    """Collects jobs from HelloWork domain/metier listing pages + JSON-LD job pages.

    Configuration (sources.yaml -> config sub-key):
        domains               List of HelloWork domain slugs (e.g. "informatique",
                               "data-et-ia") whose full metier taxonomy is discovered
                               at runtime via index-domaine_{domain}.html.
        metier_slugs           Optional explicit list of additional/override metier
                               slugs, merged with anything discovered via `domains`.
        slug_keywords          Optional mapping HelloWork domain -> keywords (#346): only the
                               metier slugs of that domain one keyword starts a word of are read
                               (slug_matches_keywords). A domain with no entry, or an empty list,
                               keeps its whole taxonomy. Explicit metier_slugs are never filtered.
        max_jobs_per_slug      Max job-detail pages to fetch per metier slug (default: 3 --
                               kept low by default since `domains` can expand to 400+
                               slugs; breadth of roles touched matters more than depth
                               per role for discovery, and depth is cheap to raise later).
        max_jobs               Optional total unique jobs across all slugs (default: unlimited).
        max_detail_pages       Without `domains` only (#322): job-detail pages one run may request,
                               shared across its listing pages (default: 150).
        regions                HelloWork region slugs (HELLOWORK_REGION_SLUGS values): each metier
                               is also read on these region facet pages; max_jobs_per_slug then
                               applies to each listing page (default: none).
        rate_limit_delay       Seconds between requests (default: 1.0 -- robots.txt sets no
                               crawl-delay; still well within polite-scraping norms).
        timeout                Per-request timeout in seconds (default: 20).
    """

    # public_page: anonymous server-rendered pages. robots.txt (re-checked 2026-10-24 for the
    # exact URLs fetched: /fr-fr/emploi/index-domaine_*.html, /fr-fr/emploi/metier_*.html and
    # /fr-fr/emplois/<id>.html) allows all three for "*" and names no group for this
    # crawler; it disallows any query string ("/*?"), /api/ and /rss/, never requested.
    access_class = "public_page"
    robots_policy = True
    robots_agent = "job-aggregator"  # product token of the User-Agent below
    robots_user_agent = _HEADERS["User-Agent"]
    # >= 1 s between requests; the full ~430-slug taxonomy at 3 jobs per slug is ~1,700
    # requests, so 3,000 only stops a runaway configuration.
    # Region facets (#307) add one listing page and its detail pages per metier and region.
    rate_policy = RatePolicy(min_delay_seconds=1.0, max_requests_per_run=8000)

    def fixture(self) -> RecordedFixture:
        return RecordedFixture("hellowork_job_page.html", self._load_fixture("hellowork_job_page.html"),
                               parse_job_page)

    def __init__(self, config: dict[str, Any] | None = None, **_: Any) -> None:
        cfg = config or {}
        super().__init__(
            timeout=int(cfg.get("timeout", 20)),
            retries=3,
            rate_limit_delay=float(cfg.get("rate_limit_delay", 1.0)),
        )
        self.domains: list[str] = list(cfg.get("domains") or [])
        self.explicit_metier_slugs: list[str] = list(cfg.get("metier_slugs") or [])
        raw_keywords = cfg.get("slug_keywords") or {}
        self.slug_keywords: dict[str, list[str]] = {
            str(domain): [str(k).strip().lower() for k in kws if str(k).strip()]
            for domain, kws in (raw_keywords.items() if isinstance(raw_keywords, dict) else [])
            if isinstance(kws, list)
        }
        self.max_jobs_per_slug: int = int(cfg.get("max_jobs_per_slug", 3))
        self.max_jobs: int | None = cfg.get("max_jobs")
        self.max_detail_pages: int = int(cfg.get("max_detail_pages", DEFAULT_MAX_DETAIL_PAGES))
        # HTTP status of a refused category or listing page (_REFUSED_STATUS_CODES), per run.
        self.refused: int | None = None
        # Set per run by _plan_depth() (#322).
        self._per_listing_cap: int = self.max_jobs_per_slug
        self._detail_budget: int | None = None
        self._detail_pages_requested = 0
        known = set(HELLOWORK_REGION_SLUGS.values())
        self.regions: list[str] = [str(r) for r in (cfg.get("regions") or []) if str(r) in known]
        # Set when a background scan (stop_on_rate_limit) meets a 429 (see collect()).
        self.rate_limited: str | None = None

    def collect(
        self,
        on_slug_done: Callable[[str, list[dict[str, Any]]], None] | None = None,
        skip_slugs: set[str] | None = None,
        shutdown_event: threading.Event | None = None,
    ) -> CollectorResult:
        """Collect jobs across every resolved metier slug.

        Args:
            on_slug_done: optional callback invoked after a metier slug's
                listing + detail pages have all been attempted (whether or
                not any jobs were found for it), with the slug name and the
                jobs collected for just that slug. Lets a caller persist
                results incrementally instead of waiting ~30 minutes for
                this whole method to return — see src/hellowork/scanner.py,
                which uses this to stage jobs and checkpoint scan progress
                as it goes, so an interruption doesn't lose everything
                collected up to that point.
            skip_slugs: metier slugs to skip entirely — the resumable
                checkpoint's already-completed slugs from a previous,
                interrupted attempt at this same scan. Not called back for
                skipped slugs (they were already reported done previously).
            shutdown_event: checked before starting the next slug and before
                each job-detail request within a slug. When set, collection
                stops promptly *without* calling on_slug_done for whatever
                slug was in progress — the checkpoint granularity here is
                per-slug (see hellowork_scan_checkpoint), so a slug is only
                ever reported "done" once every one of its job pages has
                actually been attempted, exactly mirroring how a caught
                mid-slug stop already behaves on any other early exit in
                this loop. The next scan attempt simply re-fetches that slug
                in full (safe/idempotent — insert_job() dedups), never
                skipping the jobs that were in flight.
        """
        start_time = time.time()
        errors: list[str] = []
        jobs: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        unreadable_listings = 0
        job_urls_found = 0
        self._jobposting_missing = 0
        skip_slugs = skip_slugs or set()
        # Set when a background scan (stop_on_rate_limit) meets a 429: collection stops at
        # once and the slug in progress is not checked off, so the resume re-fetches it.
        self.rate_limited = None
        self.refused = None

        metier_slugs, discovery_errors = self._resolve_metier_slugs()
        errors.extend(discovery_errors)

        if not metier_slugs:
            errors.append("No metier slugs available (no domains/metier_slugs configured or resolved)")
            return CollectorResult(
                source_name="hellowork",
                jobs=[],
                errors=errors,
                duration_seconds=time.time() - start_time,
            )

        self._plan_depth(len([s for s in metier_slugs if s not in skip_slugs]))
        for slug in metier_slugs:
            if self._detail_budget is not None and self._detail_pages_requested >= self._detail_budget:
                logger.info("HelloWork: detail-page budget of %d spent; stopping before metier slug %r",
                            self._detail_budget, slug)
                break
            if shutdown_event is not None and shutdown_event.is_set():
                logger.info(
                    "HelloWork: shutdown requested — stopping before metier slug "
                    "%r (checkpoint already reflects the last completed slug).",
                    slug,
                )
                break
            if self.max_jobs is not None and len(jobs) >= self.max_jobs:
                break
            if slug in skip_slugs:
                continue

            # The metier page, then its region facet pages (#307); one checkpoint unit.
            listings = [(None, _METIER_URL.format(slug=slug))] + [
                (region, _METIER_REGION_URL.format(slug=slug, region=region)) for region in self.regions]
            slug_jobs: list[dict[str, Any]] = []
            slug_interrupted = False
            slug_unreadable = False
            for region, listing_url in listings:
                where = f"metier '{slug}'" + (f" in region '{region}'" if region else "")
                try:
                    self._enforce_rate_limit()
                    response = self._fetch_with_retry(listing_url, headers=_HEADERS)
                    job_urls = extract_itemlist_urls(response.text)
                except RateLimited as exc:
                    self.rate_limited = str(exc)
                    slug_interrupted = True
                    break
                except (httpx.HTTPError, RuntimeError) as exc:
                    if (region is not None and isinstance(exc, httpx.HTTPStatusError)
                            and exc.response.status_code in (404, 410)):
                        # HelloWork has no region page for a metier with no offers there:
                        # nothing to read, not a failure (#346).
                        logger.debug("HelloWork: no region page for %s", where)
                        continue
                    errors.append(f"HelloWork: failed to list jobs for {where}: {exc}")
                    if region is None:
                        self._note_refusal(exc)
                        slug_unreadable = True
                        break
                    continue
                if not job_urls and not has_itemlist(response.text):
                    # "no jobs" and "a page we can no longer read" both yield 0 URLs: only the second has no list
                    # Not checked off (no on_slug_done), like a failed fetch: a resume retries it.
                    unreadable_listings += 1
                    logger.warning("HelloWork: no ItemList JSON-LD on the listing page for %s", where)
                    if region is None:
                        slug_unreadable = True
                        break
                    continue
                if not job_urls:
                    self._note_empty_result()  # the list is there and empty: no offer for this role today

                logger.info("HelloWork: %d job URLs found for %s", len(job_urls), where)
                job_urls_found += len(job_urls)
                if self._read_listing_jobs(job_urls, slug, jobs, slug_jobs, seen_ids, errors, shutdown_event):
                    slug_interrupted = True
                    break
            if slug_unreadable:
                continue

            if slug_interrupted:
                # Do NOT call on_slug_done — this slug did not actually
                # finish, so it must not be checked off in the checkpoint
                # (that would make the next resume skip it and permanently
                # lose whatever job pages were never reached).
                break

            # This slug's listings were read and all their detail pages have been
            # attempted (successfully or not) — safe to check off, even with 0 jobs.
            if on_slug_done is not None:
                on_slug_done(slug, slug_jobs)

        if job_urls_found and not jobs and not self.rate_limited:
            # The October 2026 failure class: pages answered, offers listed, none could be read.
            errors.insert(0, f"HelloWork: {job_urls_found} job URL(s) were listed but no offer could be read "
                             f"({self._jobposting_missing} job page(s) without JobPosting JSON-LD) - the page "
                             "format may have changed")
        if unreadable_listings:
            # First: the likeliest root cause when many pages fail, and kept by capped error lists
            errors.insert(
                0,
                f"HelloWork: {unreadable_listings} listing page(s) carried no ItemList JSON-LD, so no job "
                "could be read from them - the page format may have changed",
            )
        duration = time.time() - start_time
        self._log_collection("hellowork", len(jobs), errors, duration)
        return CollectorResult(
            source_name="hellowork",
            jobs=jobs,
            errors=errors,
            duration_seconds=duration,
            metadata={"metier_slugs_queried": len(metier_slugs), "regions": list(self.regions),
                      "job_urls_found": job_urls_found, "jobposting_missing": self._jobposting_missing,
                      "per_listing_cap": self._per_listing_cap, "detail_budget": self._detail_budget,
                      "detail_pages_requested": self._detail_pages_requested},
        )

    def _plan_depth(self, pending_slugs: int) -> None:
        """How many offers each listing page may read in this run (#322).

        With `domains` (the wide taxonomy): `max_jobs_per_slug`, no run budget beyond RatePolicy.
        Without: the `max_detail_pages` budget shared across the run's listing pages, never fewer
        than `max_jobs_per_slug` per page; a page lists ~20 offers, so few pages read them all.
        """
        self._detail_pages_requested = 0
        if self.domains:
            self._detail_budget = None
            self._per_listing_cap = self.max_jobs_per_slug
            return
        listing_pages = max(1, pending_slugs * (1 + len(self.regions)))
        self._detail_budget = self.max_detail_pages
        self._per_listing_cap = max(self.max_jobs_per_slug, self.max_detail_pages // listing_pages)
        logger.info("HelloWork: %d listing page(s), up to %d offer(s) each, %d detail page(s) at most",
                    listing_pages, self._per_listing_cap, self._detail_budget)

    def _read_listing_jobs(
        self,
        job_urls: list[str],
        slug: str,
        jobs: list[dict[str, Any]],
        slug_jobs: list[dict[str, Any]],
        seen_ids: set[str],
        errors: list[str],
        shutdown_event: threading.Event | None,
    ) -> bool:
        """Read up to the run's per-listing cap of job pages of one listing page (see _plan_depth).
        True when interrupted (shutdown or 429): the slug must not be checked off."""
        fetched_for_slug = 0
        for job_url in job_urls:
            if shutdown_event is not None and shutdown_event.is_set():
                logger.info(
                    "HelloWork: shutdown requested — stopping mid metier slug "
                    "%r after %d/%d job(s); slug will be retried in full on the "
                    "next scan (not marked complete).",
                    slug, fetched_for_slug, len(job_urls),
                )
                return True
            if fetched_for_slug >= self._per_listing_cap:
                break
            if self.max_jobs is not None and len(jobs) >= self.max_jobs:
                break
            if self._detail_budget is not None and self._detail_pages_requested >= self._detail_budget:
                break

            job_id_match = _JOB_ID_RE.search(job_url)
            job_id = job_id_match.group(1) if job_id_match else None
            if job_id and job_id in seen_ids:
                continue

            self._detail_pages_requested += 1
            try:
                self._enforce_rate_limit()
                detail_response = self._fetch_with_retry(job_url, headers=_HEADERS)
            except RateLimited as exc:
                self.rate_limited = str(exc)
                return True
            except (httpx.HTTPError, RuntimeError) as exc:
                errors.append(f"HelloWork: failed to load {job_url}: {exc}")
                continue

            ld = extract_jobposting_ld(detail_response.text)
            if not ld:
                # Counted (#307): France Travail offers republished by HelloWork carry none.
                self._jobposting_missing += 1
                logger.warning("HelloWork: no JobPosting JSON-LD found at %s", job_url)
                continue

            if job_id:
                seen_ids.add(job_id)
            raw_job = map_jobposting_ld_to_raw(ld, job_url, job_id)
            jobs.append(raw_job)
            slug_jobs.append(raw_job)
            fetched_for_slug += 1
        return False

    def _note_refusal(self, exc: Exception) -> None:
        """Remember that the site refused a page every offer behind it depends on."""
        if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in _REFUSED_STATUS_CODES:
            self.refused = exc.response.status_code

    def _resolve_metier_slugs(self) -> tuple[list[str], list[str]]:
        """Return the deduplicated metier slug list (domain taxonomy + explicit), and any errors."""
        errors: list[str] = []
        seen: set[str] = set()
        resolved: list[str] = []

        for domain in self.domains:
            index_url = _DOMAIN_INDEX_URL.format(domain=domain)
            try:
                self._enforce_rate_limit()
                response = self._fetch_with_retry(index_url, headers=_HEADERS, parsed=False)  # taxonomy, no offer
            except RateLimited as exc:
                self.rate_limited = str(exc)
                break
            except (httpx.HTTPError, RuntimeError) as exc:
                errors.append(f"HelloWork: failed to load domain taxonomy for '{domain}': {exc}")
                self._note_refusal(exc)
                continue

            slugs = _METIER_SLUG_RE.findall(response.text)
            keywords = self.slug_keywords.get(domain)
            if keywords:
                listed = len(slugs)
                slugs = [s for s in slugs if slug_matches_keywords(s, keywords)]
                logger.info("HelloWork: domain '%s': %d of %d metier slugs match the profile's domains",
                            domain, len(slugs), listed)
            new_count = 0
            for slug in slugs:
                if slug not in seen:
                    seen.add(slug)
                    resolved.append(slug)
                    new_count += 1
            logger.info("HelloWork: domain '%s' contributed %d metier slugs (%d new)",
                        domain, len(slugs), new_count)

        for slug in self.explicit_metier_slugs:
            if slug not in seen:
                seen.add(slug)
                resolved.append(slug)

        return resolved, errors
