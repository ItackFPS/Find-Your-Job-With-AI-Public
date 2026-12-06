# Collector validation

Status: Phase B B8-G, 2026-11-15. Since issue #344 (ADR 0037, superseding ADR 0032) the collection freeze is
deleted and validation no longer gates collection: every configured source is collected. This page stays as
the record of what each collector was checked against (owner decision D7), and says what "its own validation"
means. The list itself is code: `src/collectors/validation.py` (`python -m src.collectors.validation` prints
it), and `tests/test_collector_validation.py` keeps it complete and checks that every test it cites exists.

## The eight criteria

They are the ones D7 names. Each one is judged on three kinds of evidence.

| Criterion | What it must show |
|---|---|
| coverage | the collector asks for what the profile needs and reaches the offers it should (query plan, page plan) |
| reliability | answers are parsed as intended, and a changed page format is detected (fixture, canary) |
| latency | requests are spaced as the source asks; the collection time per run is known and acceptable |
| deduplication | the same offer is kept once, within a query, across queries and across runs |
| pagination | the collector stops at the end of a listing, respects its page cap and says why it stopped |
| error handling | HTTP errors, network failures and malformed answers are reported, never raised, and do not stop the run |
| source enablement | the collector runs when its configuration provides it (one rule, B4-A; ADR 0037) |
| access rules | robots.txt, crawl delay, request cap, credentials and terms of use are respected |

Evidence kinds:

- **offline**: tests that run without contacting the source (fixtures, mocks, replays);
- **supervised**: what only a live run can show (yield per request, real collection time, credentials). A
  supervised run needs the owner's explicit authorisation for that one collector; none is authorised today
  (OQ-2: replay only);
- **open**: a known gap or finding that must be resolved, or explicitly accepted by the owner, first.

## How a collector becomes validated

1. Every criterion has offline evidence and no open item remains (`ready_for_supervised_check()`).
2. The owner authorises one supervised run for that collector; its results (yield per request and per second,
   collection seconds, errors) are recorded in a validation record.
3. A code change adds the collector to `VALIDATED_COLLECTORS` with a reference to that record.
4. The user turns it back on in the application. An update never does it.

## State on 2026-11-30

`ok` = offline evidence present; `ok + S` = offline evidence present, supervised check pending; `ok + R` =
offline evidence and supervised check recorded (see the validation record below); `none` = no offline evidence
yet; **open** = open item.

| Collector | coverage | reliability | latency | deduplication | pagination | error handling | enablement | access rules |
|---|---|---|---|---|---|---|---|---|
| france_travail | ok + R | ok | ok + R | ok | ok | ok | ok | ok + R |
| france_travail_web | ok + R | ok | ok + R | ok | ok | ok | ok | ok |
| indeed | ok + R | ok | ok + R | ok | ok | ok | ok | ok + R |
| hellowork | ok + R | ok | ok + R | ok | ok | ok | ok | ok |
| bundesagentur | ok + S | ok | none | ok | **open** | ok | ok | **open** |
| arbetsformedlingen | ok + S | ok | none | ok | **open** | ok | ok | ok |

Not configured (no source configured, validation not started): greenhouse, lever, smartrecruiters, workingnomads, remote,
rss. RemoteOK, Jobicy and We Work Remotely are removed (owner decision D10). EURES and LinkedIn are removed
(owner decision, 2026-11-24).

### Open items

- **bundesagentur, pagination** and **arbetsformedlingen, pagination**: one bounded page per search term; no
  test of what lies beyond it.
- **bundesagentur, access rules**: the API key is documented by a third-party project; the source is opt-in.

### Supervised checks

Done for france_travail, indeed and hellowork (validation record 2026-11-24) and france_travail_web
(validation record 2026-11-30). Still not done for the others: newly discovered useful offers per request and per second (`src/pipeline/counts.py`), and collection
seconds per run (`by_source.seconds`) within a range agreed for that source.

## Validation record 2026-11-24

Owner-authorised supervised runs (collector mission, 2026-11-24) on an isolated installation (separate
checkout and data directory, a test profile: nurse, home Clermont-Ferrand, 60 km), with the collector PRs
#304, #306, #308, #311, #315 and #316 merged locally (and #309 and #313, both closed since). The owner
reactivated the collectors in that installation; this change does not reactivate anything. EURES was part of
these runs and has been removed since (owner decision, 2026-11-24, #318); its rows are kept as a record only.

Run `726e9c1a` (all four sources, outcome `successful`, 248 s, 0 errors; 7,692 collected, 1,069 removed as
duplicates, 5,101 kept):

| Source | Requests | Seconds | Collected | Accepted | New useful | Useful per request | Useful per second |
|---|---|---|---|---|---|---|---|
| france_travail | 63 | 12.1 | 5,580 | 3,487 | 3,068 | 48.7 | 254.6 |
| eures (removed since) | 5 | 42.5 | 250 | 81 | 81 | 16.2 | 1.9 |
| indeed | 27 | 40.3 | 1,853 | 1,526 | 86 | 3.2 | 2.1 |
| hellowork (scan) | 12 pages (3 listings + 9 offers, scan log) | 11.9 | 9 | 7 | 0 | 0 | 0 |

HelloWork reads at most `max_jobs_per_slug` (3) offers per listing page: 9 of the 60 listed offers. Its
yield is bounded by that setting, not by the source (#322).

Run `0758e848` (failure injection: a wrong France Travail secret): the preflight is DEGRADED with
`ft_auth_invalid_client`, France Travail is skipped with that reason and its 3,486 stored offers are kept,
EURES reads deeper (500 collected, 10 requests), Indeed 1,879 collected, 0 errors, outcome `successful`. The
secret appears nowhere in the log. That the outcome stays `successful` with France Travail skipped is a
reporting gap (#321).

Accepted by the owner: Indeed's terms-of-use risk (stated in the README since ADR 0037; the first 403
or 429 stops the run's searches). France Travail API access is granted to the installation (the owner's own
credentials).

## Validation record 2026-11-30

France Travail web (#323), the only official French source for a user without France Travail API
credentials. Owner-authorised supervised runs, one per profile, through the product's run path
(`PipelineRunner`) on main `5c219b2`: a temporary copy of `config/`, a temporary database, every other
source inactive, the freeze lifted in that process only. Profiles: the G-MO-T fixture profiles
(`tests/fixtures/evaluation/datasets/`, not real people), home Lyon, 50 km.

| Profile | Run | Requests | Seconds | Collected | Passed filter | New useful | Useful per request | Useful per second |
|---|---|---|---|---|---|---|---|---|
| nurse (non-IT), occupation "Infirmier" picked | `ftw-a477666f` | 5 | 4.4 | 60 | 59 | 44 | 8.8 | 10.1 |
| sysadmin (IT preset `systems`) | `ftw-1ee8b960` | 5 | 4.4 | 46 | 30 | 10 | 2.0 | 2.3 |
| nurse, `target_domains: [healthcare]` only, no occupation | `ftw-6c365a5c` | 2 | 1.4 | 0 | – | – | – | – |

Requests are robots.txt, the sitemap and one listing page per occupation × département that France Travail
publishes for the search area (3 here); 0 errors in every run. The IT run's rejections: 15 title keywords,
3 principal-skill gate, 1 too old. The B8-A finding (broad preset codes: 1 useful offer of 363 replayed) does
not hold live for this IT profile (10 of 46); it is closed on that evidence.

Coverage limits, recorded and accepted with this validation:

- Each listing page shows about 20 offers and no other page of it is read, so the source brings at most about
  20 offers per occupation and département (60 for the nurse here), far fewer than France Travail holds.
- Extracts are about 200 characters; the full text sits behind `t:ac=`, which robots.txt disallows (#273).
- A profile whose line of work is a domain name with no occupation picked (the third run) matches no
  occupation page and searches nothing: the run says so (`skipped`, with the reason), it is not a failure. A
  user picks an occupation on the Profile page; profiles without one get nothing from this source.

This change only added `france_travail_web` to `VALIDATED_COLLECTORS` (since ADR 0037 the list is a record and
turns nothing on).

## Limits

- Every "ok" without "+ R" is offline evidence only. Live behaviour is recorded for the collectors of
  the validation record, on one profile and one day; it is unverified for the others.
- The table is a snapshot; the module is the source of truth.
