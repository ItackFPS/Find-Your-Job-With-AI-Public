# Integration plan — batch 2026-12-02 (#324, #274, #268, #266, #325, check of #283)

Base: `origin/main` at `65a0aed`. One worktree for the whole batch (detached HEAD, no branch).
Each issue is implemented in turn and gets its own commit(s). The orchestrator pushes to `main`
after the final review. This file is committed alone as commit 0 (`docs(automation): ...`, Part C),
so no fix commit mixes code and docs (CLAUDE.md §11.6), and is amended only by new commits.

Pushing straight to `main` (no branch, no pull request) is the repository's current rule:
CLAUDE.md §11.1 at `65a0aed` (changed by `89f7d40 chore(git): work directly on main instead of
branch + PR`, at the owner's request of 2026-12-02) reads "Commit and push to `main` directly.
Only create a branch or a pull request when the user explicitly asks for one."

## Part A — Shared

### A.1 Glossary (project terms used below)

| Term | Meaning |
|---|---|
| Source / collector | A job site the app reads offers from (France Travail web, Indeed, HelloWork, Bundesagentur…). A *collector* is the code that reads one source type. |
| Run / pipeline run | One search: collect → normalize → filter → requirements gate → score → store. Recorded in the `pipeline_runs` table; its per-source results are in `stats_json.by_source`. |
| `by_source` row | One dict per source in a run's stats: `collected`, `accepted`, `errors`, `status` (`completed`/`partial`/`failed`/`skipped`/`paused`), `reason` (English text), optional `reason_key` (a stable key the UI translates, added by #248), plus breaker fields. |
| Collection freeze ("collection paused") | A temporary app-wide switch (`src/collectors/freeze.py`, owner decision D7, #320). While it is on, a collector contacts its source only once it is *validated* and the user *reactivated* it; `GET /api/collection/status` lists each collector with `allowed`. A frozen source's run row has `status: skipped`, `reason_key: frozen`. |
| Circuit breaker | Per-source protection (`src/pipeline/circuit_breaker.py`): after `FAILURE_THRESHOLD` (3) failed runs in a row the source is *paused* until `paused_until`, then retried. A paused source's run row has `status: paused`. |
| `SourceStats` | The Pydantic API model (`src/api/schemas.py:196`) every run's `by_source` row passes through for `GET /api/pipeline/runs*`, the SSE stream and `/api/dashboard` (via `_build_run_stats`, `src/api/routes/pipeline.py:243`). It is a whitelist: a key it does not declare is dropped. |
| Settings › Sources | Frontend card `frontend/src/components/settings/SourcesCard.tsx`, fed by `GET /api/sources/overview` (`src/api/routes/sources.py:106`) and `GET /api/collection/status`. |
| Decision journal | Table `job_decisions` (created by `DecisionStorage.init_db`, `src/decisions/storage.py:75`): one row per (run, offer) with the outcome (`accepted`/`rejected`), the offer's `source` and `content_hash`. |
| `job_scores` | One row per (run, accepted offer) with its scores (`src/storage/runs.py:133`). The run's list is built from it (`get_job_ids_for_run`). |
| Orphan | A `job_decisions`/`job_scores` row whose `job_id` has no `jobs` row (definition in `tests/replay/inventory.py`). Rejected decisions without a row are normal (rejected offers are not stored) and are never orphans. |
| P-031 / #201 | The bug that created orphans: before #201, `upsert_jobs_batch` skipped an offer whose (source, content_hash) was already stored under another id, but the journal and scores used the new id. #201 added `Storage.align_stored_ids` (`src/storage/sqlite.py:320`), which now gives such an offer the stored row's id; the rule there is "same source + same content hash, oldest row wins". |
| Data cleanup | Settings › Data › "remove old expired offers" (`src/storage/cleanup.py`): deletes `jobs` rows but deliberately keeps their journal history. Those journal rows also have no `jobs` row but are *not* bugs. |
| `db_migrations` | Table recording one-shot data changes by name, so each runs once per database (`src/storage/migrations.py`). |
| `backup_database` | `src/storage/migrations.py:118`: copies `jobs.db` to `data/backups/` with SQLite's backup API; returns `None` (and logs) when it cannot (low disk, pending erasure, error). With a `label`, the copy is its own series and is never rotated away. |
| Requirements gate / principal skill | `src/requirements/`: decides if an offer is eligible. The *principal-skill* check rejects an offer whose **title** centers on a technology the profile lacks (`principal_skill.py`, `_CORE_LANGUAGES` lines 70-96, `_extract_tech_tokens_from_title` lines 331-393). It runs inside `RequirementExtractor._extract_heuristic` (`extractor.py:281`) and the gate turns its findings into hard rejections (`gate.py` `_check_principal_skills`, ~580). |
| Preset | A line-of-work vocabulary file in `config/presets/` (only `it.yaml` today), parsed by `src/discovery/presets.py`. It *applies* to a profile when one of its `applies_to_domains` matches the profile's domains resolved by `effective_domains` (`src/pipeline/domain_vocabulary.py:153`). "IT-preset profile" = a profile the IT preset applies to. |
| G-MO-T goldens | Six recorded non-private occupation profiles (accountant, chef, nurse, sales, sysadmin, warehouse) whose gate decisions must not move (`tests/test_g_mo_t_gate.py`, `tests/fixtures/evaluation/golden/`). |
| "Listed set" | The offers the main Jobs list shows for given filters (latest visible run, weak-evidence lane removed, restored sources merged, hidden/switched-off removed…). `/api/jobs/count`, `/countries`, `/list-status` and `/api/dashboard` all count this same set (#253) through `_all_listed` (`src/api/routes/jobs.py:531`). |

### A.2 Issues covered and implementation order

| Order | Issue | Classification | Severity | Commits |
|---|---|---|---|---|
| 1 | #324 Sources page shows "Collectée" + English reason while collection is paused | bug (UI) + API contract gap | P2, low risk | 1 |
| 2 | #274 Translate the circuit-breaker pause reason | bug (UI/i18n), small contract addition | P3, low risk | 1 |
| 3 | #268 Repair pre-existing orphan decisions/scores | bug (data) — one-shot data migration | P2, medium risk (deletes rows) | 1 |
| 4 | #266 IT vocabulary in `src/` affects non-IT profiles | bug (eligibility, profession-agnosticism) | P2, medium risk (eligibility) | 3 |
| 5 | #325 `/api/dashboard` ~21 s on ~6,600 offers | performance | P2, medium risk (shared list code) | 1 |
| 6 | #283 Dashboard "Running…" lag (check after #325) | bug (UI freshness); residual after #325 fixed by a small extra change (owner Q4) | P3, low risk | 2 |

Why this order: #274 builds on #324's `SourceStats.reason_key` pass-through and touches the same
frontend files, so it comes right after. #268, #266 and #325 touch disjoint code and could go in
any order; #325 goes before #283 because #283 is measured and finished on top of it. Each commit leaves the
touched area's tests green.

### A.3 Files touched by more than one issue

| File | Issues | How the changes combine |
|---|---|---|
| `src/api/schemas.py` (`SourceStats`) | #324 adds `reason_key`; #274 adds `last_failure_reason` | Two independent optional fields, both `str | None = None`. #274's commit edits after #324's. |
| `frontend/src/components/settings/SourcesCard.tsx` | #324 status label; #274 hide duplicate reason + "Last error" line | Different JSX lines (label at line 62-64; last-search block 84-104). |
| `frontend/src/locales/{en,fr}/translation.json` | #324 new `settings.sources.pausedLabel`; #274 new `sourceStatus.reason.breaker_paused`, `sourceStatus.lastError`, `settings.sources.lastError` | New keys only; no existing key changes. |
| `frontend/src/pages/__tests__/Settings.test.tsx` | #324 and #274 tests | New `it(...)` blocks only. |
| `tests/test_source_breaker.py` | #324 (reason_key kept by `_build_run_stats`), #274 (extend `test_run_api_returns_the_new_fields`) | New/extended assertions. |
| `src/api/routes/jobs.py` | #325 only | #283 does not edit it (its backend change is in `src/api/routes/dashboard.py`). |
| `tests/test_job_list_api.py` | #325 (call-count and parity tests), #283 (`test_dashboard_reads_the_run_state_last`) | New test functions only; #283's commit comes after #325's. |
| `src/requirements/extractor.py` | #266 commits 4 (technology gate switch) and 6 (requirements prompt examples) | Different parts of the file: `__init__`/`_extract_heuristic`/`_parse_llm_response`/`_merge` vs the `_LLM_EXTRACTION_PROMPT` constant. |

No two issues edit the same function except `SourceStats` (additive fields).

### A.4 Interactions and conflicts

- #324 ↔ #274: #274's French breaker sentence on Dashboard/Pipeline only reaches the browser
  because #324 makes `SourceStats` keep `reason_key`. Implementing #274 alone would not show it.
- #325 ↔ #283: #283's lag partly came from `/api/dashboard` being slow (fixed by #325); the rest
  (5 s poll, run state read before the listing) is fixed by #283's two commits (owner Q4).
- #266 ↔ G-MO-T goldens: #266's first commit turns the technology checks (title, description, AI)
  off for non-IT profiles; the goldens had 0 title-check rejections (investigation) and the
  prototype of the role-word rule left them unchanged, so they must stay unchanged —
  `tests/test_g_mo_t_gate.py` is the guard. If a non-IT golden decision moves because of the
  description path, the implementer stops and reports it (the owner then decides; a golden is
  never re-recorded silently).
- #268 ↔ #332 (journal retention, already on `main`): independent. Retention deletes journal rows
  older than 90 days by age; #268 deletes only provable duplicates once. Both use
  `backup_database` with their own label.
- #268 ↔ #289 (other open issue on orphans): kept separate by orchestrator decision.
- No conflict with `src/decisions` changes of `65a0aed`.

### A.5 Owner answers used (quoted from the owner's chat answers of 2026-12-02)

#324 / #274:
- "Label for a frozen source on Settings > Sources: "En pause" (replace "Collectée" whenever the collector is not allowed)."
- "Breaker pause wording: French sentence ("En pause après N échecs, nouvel essai le …") + second line "Dernière erreur : <raw site text>" (raw text untranslated)."
- "Runs recorded before the fix: leave as recorded (English stays on old rows)."
- "Duplicate pause on the Sources page: HIDE the duplicate — do not show the last-run reason while the source is breaker-paused (the "En pause après N échecs… Réessayer" line remains)."
- "Last search result while collection is frozen: keep it as is (history, date shown; reasons now French)."
- Orchestrator engineering decision: "fix the SourceStats.reason_key gap as part of #324."

#268:
- "Repair: DELETE the leftovers (not relink)."
- "Which: only the bug duplicates — orphans whose (source, content_hash) matches a stored row; the history of offers the owner removed via Settings > Data cleanup is kept."
- "How: automatically once at the next app start as a recorded one-shot data migration, after an explicit backup copy of the database to data/backups/ regardless of size; if the copy fails nothing is deleted and it retries at the next start."
- Orchestrator engineering decisions: "keep separate from #289; acceptance criterion reads "0 repairable orphans"."

#266:
- "Title tech check: BOTH, as two separate commits: (1) apply the principal-skill title check only to IT-preset profiles; (2) then, for IT profiles too, count a language token only next to a role word ("Développeur Java"), like the existing "R" rule."
- "Word list: keep in code now (used only for IT profiles); moving it to config/presets/it.yaml becomes a separate follow-up issue."
- "AI prompts: mixed examples (Excel, SAP, CACES, Python…) in both prompts (job-understanding and requirements), bump the prompt version, keep field names."
- "Skill tags from description (normalize fallback): separate follow-up issue, not in this batch."
- Orchestrator engineering decisions: "tests = behaviour test (non-IT profiles not rejected for the reproduced titles) + targeted vocabulary test on the gate lists/prompt examples; correct the ADR 0029 "inert" sentence."

#325 / #283:
- "Exact live numbers, no caching. If the count is still slow on a big database: load the page at once and fill the count a moment later ("…" placeholder)."
- "#283: check it after the #325 fix; close it with this work if the "Running…" lag is gone, otherwise report what remains."

Owner answers to the plan's questions of A.6 (chat, 2026-12-02, quoted from the answers file):
- #266 Q1: "Everywhere" — title, description AND the AI-claimed principal technologies path: a non-IT profile is never rejected for a "programming language"; IT profiles keep the check. Owner's principle in their words: "the app should look for all the job IT and NON IT".
- #266 Q2: "Job word anywhere in title" (role noun anywhere in the title, e.g. the unused _ROLE_NOUNS_PATTERN + "lead"); keeps current IT results.
- #266 Q3: "Yes, use the domain" — IT profile = profile whose domain resolves to the IT preset; skills-only IT profiles lose the title check.

Consequences for issue handling: moving the IT word list to `config/presets/it.yaml` (#266 AC2)
is deferred by the owner to a separate follow-up issue (owner's answer above: "moving it to
config/presets/it.yaml becomes a separate follow-up issue"; draft in A.7, the owner creates it).
Commits 4-6 use `Refs #266` (no auto-close); #266 is closed by the owner/orchestrator only after
that follow-up issue exists, never by a commit keyword. All follow-up issues are only drafted in
this plan (A.7) and the owner creates them. Commit 0 holds this plan alone; direct pushes to
`main` follow CLAUDE.md §11.1 (quoted in the header).
- #283 Q4: "Yes, small extra fix" — refetch the dashboard as soon as the run finishes (and read run state after the listing); then close #283.

### A.6 Questions this plan raised, and the owner's decisions

The first version of this plan raised four questions. The owner answered them all (A.5, last
block); nothing in the plan is blocked any more. Each question is kept below with its evidence,
followed by the decision now applied in Part B.
In the question texts, "commit 1" and "commit 2" of #266 are the first version's numbers; they
are now commits 4 and 5 of Part C.

**Q1 (#266) — Does "IT-only" also cover the description and AI paths?** The owner's answer (1)
names the *title* check. Two other paths use the same IT word list `_CORE_LANGUAGES` and can still
hard-reject an offer for a non-IT profile after commit 1:
- (a) description centrality (`extractor.py` `_extract_skill_importance`, `_effective_core_languages`
  at 241-246): a word from the list repeated in the description with "principalement"/"obligatoire"
  context becomes a mandatory principal skill → hard reject. Evidence (`repro_266_desc.py`, profile
  skills "Soudure, Montage mecanique", title "Operateur de production", description repeating
  "assembly"): `passes= False ["Job centers on 'assembly' (mandatory, principal) — not in candidate profile."]`.
- (b) AI on only: LLM-claimed principal technologies corroborated in the text (`extractor.py` ~583-625)
  are hard rejections too. The new mixed prompt examples (SAP, Excel, CACES) make the model more
  likely to name such tools for non-IT offers, so this path may reject more non-IT offers once AI is on.
Options: A. title only (literal reading; (a) and (b) unchanged; open a follow-up issue).
B. the same IT-preset switch also turns off (a) for non-IT profiles (non-IT profiles never get an
IT-list rejection; a "Comptable — SAP obligatoire, principalement SAP" offer is then not rejected
for an accountant without SAP; it is still scored).
C. B plus (b): for non-IT profiles LLM-claimed principal technologies become flags, not rejections.
Recommendation: **B** now (same switch, small change, closes the reproduced non-IT rejection) and
(b) as a follow-up issue measured with AI on, because it changes AI-on behaviour that this batch
cannot test with a real model.
**Decision (owner): "Everywhere" — option C.** For a non-IT profile none of the three paths
(title, description centrality, AI-claimed principal technologies) can reject; IT profiles keep
all three. Applied in #266 commit 4.

**Q2 (#266 commit 2) — What does "next to a role word" mean?** Prototype on a scratch copy
(not the worktree) with the role words of the unused `_ROLE_NOUNS_PATTERN` (`principal_skill.py:243`):
- Strict adjacency (role word immediately before/after the language, exactly the "R" rule):
  5 pinned IT tests fail — `tests/test_requirement_benchmark.py`:
  `TestCase03_RustMandatoryReject::test_rust_backend_engineer_title` ("Rust Backend Engineer"),
  `TestBehavioralRegression::test_rule2_unknown_principal_tech_in_description` ("Ingénieur de développement Java"),
  `::test_rule6_ou_alternative_not_rejected` ("Développeur Backend Java ou Node.js", the OR-flag is lost),
  `::test_rule6_slash_tech_still_rejects` ("Tech Lead Java / React"),
  `TestDotNetNormalization::test_dotnet_aspnet_rejects` ("Développeur(se) Confirmé(e) ASP.NET (H/F)").
  An IT profile without those languages would then be shown these offers (looser IT gate).
- Co-occurrence (the language counts only when the title also contains a role word anywhere;
  list = `_ROLE_NOUNS_PATTERN` + "lead"): all 478 tests of the 13 gate/evaluation test files pass,
  G-MO-T goldens unchanged. (Round-1 note: the first prototype used a hand-written role regex and
  gated only the language loop; the re-run with the exact rule of #266 commit 5 — both loops — gives
  the same 478 passed, 2 skipped; see #266 commit 5.) Titles with no role word ("Java / Spring Boot", "Responsable
  Go-to-Market", "Comptable SAP") no longer reject an IT profile; "Technicien Assembly" still does
  ("technicien" is a role word).
Recommendation: **co-occurrence**. Strict adjacency needs the owner to accept loosening the 5
pinned IT cases (tests would be changed, which needs explicit approval per CLAUDE.md §11.8).
**Decision (owner): role word anywhere in the title (co-occurrence).** Applied in #266 commit 5;
no existing test changes.

**Q3 (#266) — Profiles with no matching preset but IT skills.** After commit 1 a developer whose
profile has skills (e.g. "Python") but no target domain that resolves to the IT preset gets no
title check (offers like "Développeur Rust" are no longer rejected for them; they are still
scored low). Options: A. accept (literal owner answer; ADR 0029 already says a skills-only
profile lifts no line of work); B. also enable the check when the profile's skills contain a
language of `_CORE_LANGUAGES`. Recommendation: **A** (B re-introduces the IT word list as a
switch for every profile, which is what #266 removes).
**Decision (owner): option A — IT is detected from the profile's domain (preset) only.**

**Q4 (#283) — A residual "Running…" lag of up to ~5 s remains after #325.** Measured/read:
after #325, `/api/dashboard` answers in 0.17-0.33 s on 7,000 offers (A: §5 Evidence), so the
server-side staleness (it reads `runner.is_running()` before the listing, `dashboard.py:34`) drops
from 7-21 s to < 0.4 s. But the Run button shows "Running…" while
`isAlreadyRunning = currentRun?.status === 'running' || d.is_running` (`Dashboard.tsx:524`), and
`d.is_running` comes from the 5 s poll (`refetchInterval: 5000`, line 487); the SSE
`pipeline.completed` event does not refetch the dashboard query (`usePipelineEvents.ts` has no
invalidation). So up to ~5.4 s of "Running…" can remain after a run ends, above #283's "within 2 s".
Options: A. close #283 as "mostly fixed by #325" and leave ≤ 5 s; B. small fix in this batch
(invalidate the `['dashboard']` query on `pipeline.completed`/`pipeline.failed`, and read the
runner state after the listing in `get_dashboard`; ~6 lines + 1 vitest + 1 pytest); C. separate
issue. Recommendation: **B**, as its own commit after #325 (`Refs #283`/`Closes #283`).
**Decision (owner): option B — "small extra fix", then close #283.** Applied in #283 commits 8-9.

### A.7 Follow-up issues drafted (the owner creates them; none is created by this batch)

| Draft title | From | Why |
|---|---|---|
| Tag description skills per line of work | #266 (owner answer) | `extract_known_technologies` (normalize fallback) tags IT words from descriptions for every profile. |
| `backup_database` rotates the upgrade series whenever a label is used | #268 | `migrations.py` rotation line globs `*-upgrade-*` for any label; harmless today, surprising later. |
| Remove the unused `CollectorOut` schema | #324 | `src/api/schemas.py:469-475`, populated by no route. |
| `GET /api/jobs` loads every listed row per page | #325 | 0.46 s per page on 7,000 offers; only if it becomes slow. |
| Move the IT technology list to `config/presets/it.yaml` | #266 AC2 (owner: "becomes a separate follow-up issue") | `_CORE_LANGUAGES`, `_LANGUAGE_FAMILIES` and the platform list stay in `src/requirements/principal_skill.py` after this batch; they now apply only to profiles whose preset sets `requirements.technology_gate`, so they can move into that preset. Once this issue exists, #266 can be closed by the owner/orchestrator. |

---

## Part B — Per issue

## #324 — Sources page shows "Collectée" and an English reason while collection is paused

### Problem statement
While the collection freeze is on, Settings › Sources shows "Collectée" (Collected) next to a
source that is not contacted, and the Dashboard and Pipeline pages show the freeze reason of the
last run in English in the French interface.

### Evidence (commands + output)
`cd <worktree>; PYTHONPATH=$PWD <venv python> scratchpad/inv/repro_324_274.py`:
```
frozen row keys: ['accepted', 'collected', 'errors', 'reason', 'reason_key', 'status']
after /api/pipeline RunStats: reason_key = <ABSENT>
```
So the run row has `reason_key: frozen`, but `_build_run_stats` (used by `/api/pipeline/runs*`,
the SSE stream and `/api/dashboard`) drops it because `SourceStats` (`src/api/schemas.py:196-221`)
does not declare it. `SourceStatus.tsx:14-15` then falls back to the English `reason`.
Label: `SourcesCard.tsx:62-64` renders `t(source.collected ? 'settings.sources.collected' : 'settings.sources.notCollected')`;
`source.collected` (`sources.py:144-145`) means "configured / chosen", never the freeze.
Settings › Sources itself already receives `reason_key` (the overview copies it from the raw row, `sources.py:147-149`).

### Root cause
1. `SourceStats` lacks `reason_key` → whitelist drops it (`src/api/schemas.py:196`, used at `src/api/routes/pipeline.py:254`).
2. `SourcesCard.tsx:63` ignores the freeze state it already has (`collector.allowed`, `SourcesCard.tsx:66,121`).

### Classification & severity
Bug (UI + API contract gap). P2. Regression risk low (one optional response field; one label).

### Proposed solution
- Backend: add `reason_key: str | None = None` to `SourceStats`. Do **not** change backend
  `collected` in the overview: the reactivation toast (`SourcesCard.tsx:143`) relies on its
  meaning "configured/chosen".
- Frontend label: `!source.collected` → "Non collectée" (unchanged); else, `collector && !collector.allowed`
  → new key `settings.sources.pausedLabel` ("En pause" / "Paused"); else "Collectée". When
  `/api/collection/status` failed or is loading (`collector` undefined) the label stays as today.
  When the freeze is off, `freeze.collector_allowed` returns `True` for every type
  (`src/collectors/freeze.py:95-99`), so nothing changes outside the freeze.

### Files/components affected
`src/api/schemas.py`; `frontend/src/components/settings/SourcesCard.tsx`;
`frontend/src/locales/en/translation.json`, `frontend/src/locales/fr/translation.json`;
tests `tests/test_source_breaker.py`, `frontend/src/pages/__tests__/Settings.test.tsx`.
Consumers checked: `SourceStats` is used by `RunStats.by_source` (`_build_run_stats`) and by
`CollectorOut.last_run_stats` (`schemas.py:474`, not populated by any route — gains the field
for free). Frontend types already declare `reason_key` (`api/types.ts:158`, `Dashboard.tsx:228`, `Pipeline.tsx:80`).

### Required changes
1. `src/api/schemas.py` `SourceStats`: add `reason_key: str | None = None` with a comment
   ("fixed reason's key, `sourceStatus.reason.<key>` in the UI; absent on older runs").
2. `SourcesCard.tsx` `SourceRow`: compute the label as above.
3. Locales: `settings.sources.pausedLabel`: fr "En pause", en "Paused".

### Tests to add or modify (names + what they assert, which fail before the fix)
- `tests/test_source_breaker.py::test_run_api_keeps_a_fixed_reasons_key` — `_build_run_stats` of
  `{"by_source": {"hellowork": _not_run_row("skipped", freeze.FROZEN_REASON)}}` →
  `by_source["hellowork"].model_dump()["reason_key"] == "frozen"`; and an older row without the key
  gives `None`. **Fails before** (key absent from the dump → `KeyError`).
- `Settings.test.tsx` › `collection freeze (#320)` › `it('says a frozen source is paused, not collected')`
  — with `collection({})` (France Travail web `allowed: false`), the "France Travail (website)" item
  shows "Paused" and not "Collected"; Indeed (`collected: false`) keeps "Not collected";
  Bundesagentur (absent from the collectors list, so `collector` is undefined) keeps "Collected".
  **Fails before** (France Travail web shows "Collected").
  Allowed case, in the same test: the `collection(...)` helper (`Settings.test.tsx:182-187`) only
  overrides the `indeed` entry, so set `routes['GET /collection/status']` directly to a list where
  `france_travail_web` has `allowed: true`, and assert "Collected" on "France Travail (website)".

### Migration / compatibility
Additive optional response field; old runs return `reason_key: null` and keep their English
reason (owner: leave old rows as recorded). No DB change.

### Regression risks
A screen reading `by_source` rows now receives one more key — harmless (TS types already have it).
The label could hide that a source is configured: "En pause" is shown only for configured/chosen
sources, and the FreezeState line below explains why.

### Acceptance criteria
- A configured source whose collector is not allowed shows "En pause", never "Collectée".
- `GET /api/pipeline/runs/{id}` and `/api/dashboard` return `reason_key` for frozen rows, so the
  Dashboard/Pipeline tables show the French freeze text.
- Both new tests pass; `npm run lint`, `npx tsc -b`, `npm test` green.

### Out of scope / follow-ups
Reactivation control (separate P0 issue, already done in #320). `CollectorOut` is an unused schema — possible clean-up issue.

## #274 — Translate the circuit-breaker pause reason

### Problem statement
When a source is paused by its circuit breaker, the run row's reason is free English text
("paused after 3 failed runs in a row (last: …); tried again automatically after …") with no
`reason_key`, so it reaches the French UI in English. On Settings › Sources the pause is also
shown twice (last-run reason + the breaker line).

### Evidence (commands + output)
Same repro script:
```
breaker reason: paused after 3 failed runs in a row (last: HTTP 403 from the site); tried again automatically after 2026-12-02T18:00+00:00
reason_key(breaker reason): None
paused row: {'collected': 0, 'accepted': 0, 'errors': 0, 'status': 'paused', 'reason': 'paused after 3 failed runs in a row (last: HTTP 403 from the site); tried again automatically after 2026-12-02T18:00+00:00', 'paused_until': '2026-12-02T18:00:00+00:00', 'consecutive_failures': 3}
```

### Root cause
`paused_reason()` (`src/pipeline/circuit_breaker.py:102-106`) builds dynamic English text;
`reason_key()` (`src/pipeline/source_selection.py:48-60`) maps only fixed texts, so the paused row
built at `source_selection.py:110-113` has no key; the last error is only inside the English text.
`SourceStatus.tsx:15` calls `t(key)` with no interpolation values, so it could not say a dynamic
sentence anyway.

### Classification & severity
Bug (i18n), small additive contract change. P3. Low risk.

### Proposed solution
- Backend: the paused row gets `reason_key="breaker_paused"` and `last_failure_reason=state.last_failure_reason`
  (passed as extras to `_not_run_row`; `_not_run_row`'s own lookup returns `None` for this text, so the
  extra is not overwritten). The English `reason` stays (logs, old clients, fallback).
  `paused_until` and `consecutive_failures` are already on the row.
- API: `SourceStats.last_failure_reason: str | None = None`; the overview's `last_run` also copies
  `paused_until`, `consecutive_failures`, `last_failure_reason` (so the Sources page can say it in
  French after a manual reset, when the breaker is no longer paused but the last run row is).
- Frontend `SourceStatus`: new optional props `pausedUntil`, `consecutiveFailures`, `lastError`.
  When `reasonKey === 'breaker_paused'` and both `pausedUntil` and `consecutiveFailures` are present,
  show `t('sourceStatus.reason.breaker_paused', { count, when: formatDateTime(pausedUntil) })`
  and, if `lastError`, a second line `t('sourceStatus.lastError', { error: lastError })` (raw text,
  untranslated, owner). Missing values → the recorded `reason` (old rows unchanged).
  Callers pass the row fields: `Dashboard.tsx:237`, `Pipeline.tsx:88`, `SourcesCard.tsx:88`.
- Settings › Sources: while `source.breaker?.paused`, render the last-run `SourceStatus` with
  `reason`/`reasonKey` = `null` (badge and counts stay; owner: hide the duplicate). The breaker
  line (`SourcesCard.tsx:97-104`, "En pause après N échecs consécutifs, jusqu'au …" + "Réessayer
  maintenant") stays, and gets a second line `settings.sources.lastError` ("Dernière erreur : {error}")
  from `breaker.last_failure_reason` when present. Plan-author decision derived from the owner's
  wording answer: hiding the last-run reason removes the only place the last error appeared on this
  page, and #274's criterion "the last error stays available as detail" requires it somewhere.
- Wording (ICU, like the existing `pausedUntil`):
  fr `sourceStatus.reason.breaker_paused`: `{count, plural, one {En pause après # échec, nouvel essai le {when}.} other {En pause après # échecs, nouvel essai le {when}.}}`;
  en: `{count, plural, one {Paused after # failure, tried again on {when}.} other {Paused after # failures in a row, tried again on {when}.}}`;
  `sourceStatus.lastError`: fr `Dernière erreur : {error}`, en `Last error: {error}` (same for `settings.sources.lastError`).
  `frontend/src/i18n/__tests__/frenchWording.test.ts` forbids developer terms (e.g. "breaker") in
  French strings — the texts above contain none.

### Files/components affected
`src/pipeline/source_selection.py`; `src/api/schemas.py`; `src/api/routes/sources.py`;
`frontend/src/components/SourceStatus.tsx`, `settings/SourcesCard.tsx`, `pages/Dashboard.tsx`,
`pages/Pipeline.tsx`, `api/types.ts` (`SourceStats` + `paused_until`, `consecutive_failures`,
`last_failure_reason`), `api/sources.ts` (`last_run` same three); locales en/fr.
`Dashboard.tsx:220-228` and `Pipeline.tsx:72-80` each declare a local `SourceRow` interface, filled
by spreading a `SourceStats` (`Dashboard.tsx:242-243`, `Pipeline.tsx:95`): add the same three
optional fields (`paused_until?`, `consecutive_failures?`, `last_failure_reason?`) to both, or
`npx tsc -b` rejects the new props passed to `SourceStatus`.
Consumers checked: `run_outcome._login_failure` (`src/pipeline/run_outcome.py:44-51`) reads
`reason_key` only for `status == "skipped"` → a paused row is unaffected; `incomplete_reason` does
not treat `paused` as incomplete (unchanged). `tests/test_source_breaker.py:166` asserts the English
text, which is kept.

### Required changes
1. `source_selection.py:110-113`: add `reason_key="breaker_paused", last_failure_reason=state.last_failure_reason`.
2. `schemas.py` `SourceStats`: `last_failure_reason: str | None = None`.
3. `sources.py:149`: extend the copied key tuple with the three breaker fields.
4. Frontend as in Proposed solution; TS types updated.

### Tests to add or modify (names + what they assert, which fail before the fix)
- `tests/test_source_selection.py::test_a_breaker_pause_carries_a_key_and_the_last_error` —
  `select_sources` with a stored `BreakerState("b", consecutive_failures=3, paused_until=now+1h, last_failure_reason="HTTP 503")`
  → the row has `reason_key == "breaker_paused"`, `last_failure_reason == "HTTP 503"`, the English
  `reason` unchanged. **Fails before** (no key).
- `tests/test_source_breaker.py::test_run_api_returns_the_new_fields` — extend `row` with
  `"reason_key": "breaker_paused", "last_failure_reason": "HTTP 503"` (the test asserts every key
  round-trips). **Fails before** for `last_failure_reason`.
- `frontend/src/components/__tests__/SourceStatus.test.tsx` › `it('says a breaker pause in the interface language with the last error')`
  — `status="paused" reason="SERVER TEXT" reasonKey="breaker_paused" consecutiveFailures={3} pausedUntil="2026-12-02T18:00:00+00:00" lastError="HTTP 403"`
  → text matching `/Paused after 3 failures in a row, tried again on/` and `Last error: HTTP 403`,
  no "SERVER TEXT"; after `i18n.changeLanguage('fr')` → `/En pause après 3 échecs, nouvel essai le/`
  and `Dernière erreur : HTTP 403` (language restored in `afterEach`). **Fails before** (key missing → "SERVER TEXT").
- Same file › `it('shows the recorded reason of an old pause row')` — `reasonKey="breaker_paused"`
  without `pausedUntil` → the recorded reason. Guards old rows.
- `Settings.test.tsx` › `it('shows a breaker pause once, with the last error')` — fixture
  `bundesagentur` (last run failed with "The site did not answer", breaker paused, `last_failure_reason: 'timeout'`)
  → no "The site did not answer", the "paused after 3 failures in a row" line and "Last error: timeout"
  present, "Try again now" button present. **Fails before** (reason shown, no last-error line).
  The existing `it('lets the user retry a paused source')` must still pass unchanged.

### Migration / compatibility
Additive fields; rows recorded before the fix have no `reason_key` and stay English (owner).

### Regression risks
Date format: `formatDateTime` is locale-aware; tests use regex. ICU plural needs a number: guarded
(fallback to recorded reason when `consecutiveFailures` is null).

### Acceptance criteria
- New paused rows carry `reason_key: breaker_paused` and `last_failure_reason`; Dashboard,
  Pipeline and Sources pages show the French sentence and "Dernière erreur : <raw text>".
- Settings › Sources shows the pause once while the breaker is paused.
- Tests above pass; frontend lint/types/tests green.

### Out of scope / follow-ups
Translating the raw site error text (owner: untranslated).

## #268 — Repair pre-existing orphan offers (data migration)

### Problem statement
Databases created before #201 hold accepted decisions (and scores) recorded under an offer id
that has no `jobs` row, because the offer was stored under an older id with the same source and
content hash (P-031). The audited copies had 24 and 15 such decisions. New ones no longer appear
since #201; the old ones were never repaired.

### Evidence (commands + output)
`PYTHONPATH=$PWD <venv python> scratchpad/inv/repro268.py` (temporary DB: stored row `A`
(source greenhouse, hash h1); accepted decision + score for `B` (same source+hash, no row: the
P-031 duplicate); accepted decision + score for `C` (hash h2, row removed by Data cleanup)):
```
inventory: {'accepted_decisions': 2, 'accepted_decision_offers': 2, 'scores': 2, 'score_offers': 2, 'feedback_events': 0, 'exposures': 0}
run R1 list ids: ['B', 'C'] -> shown (have a row): []
orphans remappable by (source, content_hash): [('B', 'A'), ('C', None)]
latest decision for stored row A: None
```
`B` is a repairable (bug) orphan; `C` is cleanup history and must stay.

### Root cause
Pre-#201 `upsert_jobs_batch` content-hash skip (now prevented by `align_stored_ids`,
`src/storage/sqlite.py:320-363`); no repair of existing rows was ever written.

### Classification & severity
Bug (data integrity), one-shot data migration. P2. Medium risk: deletes rows from real databases
(mitigated by backup-first, narrow predicate, once-only, atomic transaction).

### Proposed solution
Where the data lives: the decision journal (`job_decisions`, `feedback_events`) and `job_scores`
are tables of the same `jobs.db` as `jobs` (`DecisionStorage` is built on `app.state.db_path`,
`src/api/routes/decisions.py:86`), so one connection and one backup cover all of them.

New module `src/storage/orphan_repair.py` with `repair_duplicate_orphans(db_path) -> dict[str, int] | None`,
called once from the app start (`src/api/app.py` `_lifespan`, right after `rs.init_db()` /
`recover_stale_runs()` at ~147-151, before the scheduler starts; wrapped in `try/except Exception`
+ `logger.warning` so a failure never blocks start-up — ADR 0001 fail-open).

Algorithm (own short-lived `sqlite3` connection, `timeout=30`, closed in `finally`):
1. Ensure `db_migrations` exists; if the marker `delete_duplicate_orphan_decisions` is recorded → return (once only).
2. If table `job_decisions` is absent, or it lacks a `source` or `content_hash` column
   (`PRAGMA table_info`), nothing is provably a duplicate → record the marker, return.
   (Why: `job_decisions` is created by `DecisionStorage.init_db`, which may not have run on this DB;
   the columns may be missing on very old journals.)
3. Candidates = accepted decisions with no `jobs` row whose (source, content_hash) matches a stored row:
   ```sql
   SELECT d.decision_id, d.run_id, d.job_id FROM job_decisions d
   WHERE d.outcome = 'accepted' AND d.source IS NOT NULL AND d.content_hash IS NOT NULL AND d.content_hash != ''
     AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.id = d.job_id)
     AND EXISTS (SELECT 1 FROM jobs j WHERE j.source = d.source AND j.content_hash = d.content_hash)
     AND NOT EXISTS (SELECT 1 FROM feedback_events f WHERE f.decision_id = d.decision_id)
   ```
   (`jobs(source, content_hash)` is indexed: `idx_jobs_source_content_hash`; `feedback_events(decision_id)`
   too: `idx_feedback_decision`.) Same matching rule as `align_stored_ids` (same source + same hash).
   The last line keeps any decision the user's feedback points at (`feedback_events.decision_id`,
   `src/feedback/storage.py:66`; the only table referencing `job_decisions.decision_id`): deleting it
   would leave that feedback pointing at nothing (its consumer would silently fall back to the
   offer's latest decision, `src/evaluation/feedback_dataset.py:161-170`). The line is added only
   when the `feedback_events` table exists (`sqlite_master` check); without it no feedback exists.
   "Repairable orphan" in this plan means a row this query returns.
4. No candidate → record the marker, no copy (nothing is deleted, so nothing to protect — same
   rule the owner approved for the #260 journal-retention copy).
5. Otherwise `backup_database(conn, Path(db_path), "deleting duplicate orphan decisions (#268)", label="orphan-repair")`.
   `None` (no space, pending erasure, error) → log, delete nothing, do not record the marker → retried at the next start.
6. In one transaction: delete the `job_scores` rows with the candidates' `(run_id, job_id)`
   (only when that `job_id` still has no `jobs` row), delete the candidate `job_decisions` rows,
   insert the marker. Log the counts and the backup path.

Not touched: rejected decisions; accepted orphans with no matching stored row (cleanup history,
e.g. `C`); `job_scores` orphans with no candidate decision (journal purged by retention → not
provable); decisions referenced by feedback (above); `feedback_events`/`exposure_log` rows
themselves (user activity); `job_snapshots` (unreferenced ones are
removed by the existing retention purge, `DecisionStorage.purge_records`).

Effect for the user: the deleted rows pointed at ids no list could show; the stored offer (`A`) is
unchanged and is listed again the next time a run collects it (ids now aligned by #201). Delete
(not relink) is the owner's choice.

### Files/components affected
New `src/storage/orphan_repair.py`; `src/api/app.py` (one call); `docs/architecture.md`
(backup note next to the #260 paragraph, ~line 84-92); new `tests/test_orphan_repair.py`.
Callers checked: `backup_database` (no change); `tests/replay/inventory.py` (read-only, reused by tests).

### Required changes
As above. Marker name `delete_duplicate_orphan_decisions` is permanent (never renamed, per
`migrations.py` header). Docs: the copy `data/backups/jobs-orphan-repair-<UTC time>.db` is
full-size and permanent (own series), counted by Settings › Data, deleted by hand.

### Tests to add or modify (names + what they assert, which fail before the fix)
All on temporary DBs built like `repro268.py` (`Storage`, `RunStorage`, `DecisionStorage` `init_db` in `tmp_path`).
- `test_deletes_only_the_bug_duplicates_after_a_backup` — after the call: `B`'s decision and score
  are gone; `C`'s decision and score and row `A` remain; exactly one `tmp_path/backups/jobs-orphan-repair-*.db`
  exists and still contains `B`'s decision (copy made before deleting); a "repairable orphans"
  count (query of step 3) is 0; the marker is recorded. **Fails before** (module absent).
- `test_a_decision_with_feedback_is_kept` — a `feedback_events` row (`FeedbackStorage.init_db` in the
  tmp DB) whose `decision_id` is `B`'s decision → `B`'s decision and score stay; the copy is not made
  if `B` was the only candidate.
- `test_nothing_is_deleted_when_the_backup_fails` — monkeypatch `src.storage.orphan_repair.backup_database`
  to return `None` → all rows remain, marker absent; second call with the real function → `B` deleted.
- `test_runs_once` — after a successful repair, a new duplicate orphan inserted by hand is not
  deleted by a second call (marker present).
- `test_no_copy_when_nothing_to_repair` — DB with only `C`-like history → no `backups/` file, marker recorded, rows unchanged.
- `test_database_without_a_journal` — only `Storage`/`RunStorage` initialised (no `job_decisions`) → no error, marker recorded.
- `test_a_rejected_decision_is_kept` — a rejected decision on `B`'s id is not deleted.
- `test_app_start_repairs` — with the existing `isolated_app` fixture (`tests/conftest.py:205`,
  runs the real lifespan on tmp paths), seed the tmp DB with the `B` case before `with TestClient(app)`;
  afterwards `B`'s decision is gone and the backup exists. **Fails before.**

### Migration / compatibility
One-shot data migration recorded in `db_migrations`; idempotent; atomic; backup first. No schema
change. Disk: one full-size copy (needs ≥ 1.1 × DB size free, else retried at each start with a
warning). A version-change backup may be made at the same start (`backup_on_version_change`) — two
copies then; accepted for simplicity (explicit copy requested by the owner).

### Regression risks
Deleting a non-duplicate: prevented by requiring a stored row with the same source + content hash
(the #201 rule) and outcome `accepted`. Start-up slowness: one indexed query; the copy only when
there is something to delete. Start-up failure: caught and logged.

### Acceptance criteria
- Runs only after a successful backup; nothing deleted when the copy fails; retried next start.
- Idempotent (marker); 0 repairable orphans after the repair on a copy (test).
- Cleanup history and rejected decisions untouched.

### Out of scope / follow-ups
#289 (kept separate). Relinking instead of deleting (owner chose delete). `backup_database`
rotates the `-upgrade-*` series whenever any label is used (`migrations.py` series line) — pre-existing quirk, propose an issue.

## #266 — Remove remaining IT-specific vocabulary from `src/` (#179 follow-up)

### Problem statement
The principal-skill title check uses a hard-coded IT list (`_CORE_LANGUAGES`: go, swift, assembly,
sap, ruby, java, dart, lua, perl, rust…) for every profile, so ordinary non-IT titles are rejected
for accountants, marketers, factory workers and nurses. The AI prompts' examples are IT-only.
ADR 0029 says these lexicons are "inert for other titles", which is false.

### Evidence (commands + output)
`PYTHONPATH=$PWD <venv python> scratchpad/inv/repro_266.py` (excerpt, accountant profile
"Comptabilité, Excel, Fiscalité"; the marketing, manufacturing and nurse profiles give the same list):
```
REJECT 'Go-To-Market Manager': hard=['go'] or=[]
REJECT 'Technicien Assembly (H/F)': hard=['assembly'] or=[]
REJECT 'Chargé de conformité SWIFT': hard=['swift'] or=[]
REJECT 'Comptable SAP': hard=['sap'] or=[]
REJECT 'Ruby Bar - Serveur': hard=['ruby'] or=[]
REJECT 'Infirmier(e) - Clinique Java': hard=['java'] or=[]
REJECT 'Vendeur Dart Boutique': hard=['dart'] or=[]
```
Through the real gate (`repro_266_gate.py`, skills "Comptabilité, Excel, SEO"):
```
Go-To-Market Manager -> passes= False ["Job title centers on 'go' which is not in the candidate's profile."]
Technicien Assembly (H/F) -> passes= False ["Job title centers on 'assembly' which is not in the candidate's profile."]
Chargé de conformité SWIFT -> passes= False ["Job title centers on 'swift' which is not in the candidate's profile."]
Comptable SAP -> passes= False ["Job title centers on 'sap' which is not in the candidate's profile."]
```
Preset matching of the test profiles (`matching_presets(load_presets('config'), effective_domains(...))`):
G-MO-T accountant/chef/nurse/sales/warehouse → `[]`; G-MO-T sysadmin, synthetic-ai-filter-50,
multi_profile p1/p2 → `['it']`; p4_generalist → `[]`.

### Root cause
Three paths of the requirements gate use the hard-coded IT list `_CORE_LANGUAGES`
(`principal_skill.py:70-96`) for every profile, with no profile condition:
1. **Title path.** `_extract_tech_tokens_from_title` (`principal_skill.py:331-393`) matches any
   variant as a whole word, with no role-word condition (only "R" has one, lines 349-362);
   `RequirementExtractor._extract_heuristic` (`extractor.py:281`) always calls it; each hit becomes
   a hard rejection (`gate.py` `_check_principal_skills`, ~580-605).
2. **Description path.** `_extract_skill_importance` (`extractor.py:310-463`) scans the description
   for every list word the profile lacks (`self._effective_core_languages`, built at 241-246). A
   word with "centrality" ≥ 5 (title presence, repetition, "principalement", years of experience)
   becomes MANDATORY + principal → hard rejection; centrality 2-4 → MANDATORY non-principal → score
   penalty (`gate.py` `_check_description_skills`, ~615-660). Evidence: `repro_266_desc.py`, A.6 Q1.
3. **AI path (AI on only).** `_parse_llm_response` (`extractor.py:579-625`) puts every
   principal technology the local model names *and* that appears in the text into
   `principal_skill_mismatches`, so it becomes a hard rejection like a title hit.
Prompts: `src/ai/prompt.py` schema examples (lines ~83-86 and ~129-132) and the GOOD examples of
`_LLM_EXTRACTION_PROMPT` (`extractor.py:181-191`) are IT-only.

### Classification & severity
Bug (eligibility; profession-agnosticism, #179 AC4). P2. Medium risk: changes gate decisions for
non-IT profiles (owner-approved direction: "the app should look for all the job IT and NON IT").

### Proposed solution
Vocabulary: a profile is an **IT profile** when a preset that enables technology checks applies to
it, i.e. its target domains resolve to the IT preset (owner Q3). Everything else is a **non-IT
profile**. The word list itself stays in `src/requirements` (owner: moving it is a follow-up).

**Commit 4 — technology checks only for IT profiles, on all three paths** (owner answer 1 + Q1 "Everywhere"):
- Preset flag: new optional key `requirements.technology_gate: true` in `config/presets/it.yaml`
  (documented in the file's header comment), parsed by `_parse_preset` into
  `DiscoveryPreset.technology_gate: bool = False`. Why a key and not the preset's name or
  `stats.technologies_only`: no profession name in `src/`, and the Stats-page flag has another
  meaning. Why not the existing profile switch `matching.principal_skill_gate`
  (`src/models/profile.py:277`, read at `gate.py:267`): it is a user setting, not tied to the line of
  work; turning it off also hides the OR-alternative and uncorroborated flags; and it does not cover
  the description path. Compatibility: `config/presets/` did not exist in v1.0.0
  (`git show v1.0.0:config/presets/it.yaml` fails), and the installer copies presets only when
  missing (`packaging/windows/FindYourJob.iss:90`), so the key ships together with the file.
- Helper `technology_gate_applies(profile, config_dir) -> bool` in `src/discovery/presets.py`:
  `any(p.technology_gate for p in matching_presets(load_presets(presets_root), effective_domains(profile, load_domain_keywords(config_dir))))`
  where `presets_root = config_dir` if `<config_dir>/presets` is a folder, else `DEFAULT_CONFIG_DIR`
  (`presets.py:28`, the app's own `config/`). Why the fallback: the evaluation runner and the lab
  replay strategies whose `config_dir` is a *strategy bundle* folder, which holds only
  `filters.yaml` and `scoring.yaml` (`BUNDLE_FILES`, `src/decisions/bundle_format.py:16`;
  `src/lab/bundle.py:1-4`; candidates run with `config_dir=<bundle_dir>`, `src/lab/experiment.py:206`;
  the active bundle is the lab baseline, `src/lab/__main__.py:117-124`). In such a folder
  `load_presets` returns `()` (`presets.py:146-150`), so without the fallback every IT-profile
  replay would silently lose the technology checks that production keeps, and a lab candidate would
  show spurious "fewer rejections". Presets are not part of a strategy, so reading them from the
  app's `config/` is correct; the scoring stage already does so (`load_presets()` with no argument,
  `src/pipeline/scoring.py:696`). Domain keywords still come from `<config_dir>/filters.yaml`,
  which every bundle has. (Lazy import of `effective_domains` from `src/pipeline/domain_vocabulary.py`,
  which imports nothing from `src/discovery` — no cycle; the same resolution the Stats and Skills
  pages use, `jobs.py:743`, `skills.py:36`.)
- `RequirementExtractor.__init__(..., technology_gate: bool = True)`. Default `True` keeps every
  existing direct construction (≈40 in tests, all with IT skills) unchanged; production callers
  pass the helper's value. When `technology_gate` is `False`:
  1. title path: `_extract_heuristic` uses `principal_mismatches, or_alternatives = [], []`
     instead of calling `detect_missing_principal_skills_with_or`;
  2. description path: `self._effective_core_languages = []`, so `_extract_skill_importance`
     adds no list word (no hard rejection and no penalty from IT words; why also no penalty: this
     scan only knows the IT list, so for a non-IT profile it could only ever penalise IT words).
     The job's own skill tags are still added with UNKNOWN importance (unchanged, lines 455-460);
  3. AI path: in `_parse_llm_response`, a corroborated principal technology is put in a new
     list `principal_skill_out_of_scope` instead of `principal_skill_mismatches`.
     `JobRequirements` (`src/requirements/models.py:208`, a dataclass built in `src/requirements`
     and also read by `src/ai/eligibility.py:44,56,271,312` and `src/ai/models.py` for its
     education/experience fields only — the new field is additive and unseen there) gets `principal_skill_out_of_scope: list[str] = field(default_factory=list)`;
     `_merge` (`extractor.py:~750`) unions it like the sibling lists; `_check_principal_skills`
     (`gate.py`) turns each entry into a flag, never a reason:
     `"AI named '<tech>' as the job's principal technology — not used for rejection (no technology checks for this line of work)."`
     So the claim stays visible in the decision's flags (audit) but cannot reject.
  Unchanged on purpose: AI-claimed *required skills* (`_build_llm_skill`) — they are never
  principal, so they can only lower a score, never reject, and they apply to every kind of skill
  (Excel as much as Python); the optional LLM eligibility gate (`src/ai/eligibility.py`), a
  separate semantic stage outside #266.
- Production callers pass the helper's value: `src/pipeline/orchestrator.py:866` (`config_dir` is
  the run's config folder) and `src/evaluation/runner.py:171` (`strategy.config_dir`).
  `src/evaluation/extractor_agreement.py:53` (developer tool, empty skills) unchanged.
- Rule version: the gate's decisions change, so the rule version moves from `hard-filter.v3` to
  `hard-filter.v4` in `src/requirements/gate.py:67` (`_RULE_VERSION`) and the two defaults in
  `src/requirements/models.py:248,297`. Why: every rejection reason carries `rule_version` so that
  journaled decisions made under an older rule stay distinguishable (ADR 0004), and
  `rule_versions()` (`src/decisions/strategy.py:43-60`) feeds the strategy version of new journal
  rows. Commit 5 also changes decisions but stays under v4: commits 4-6 reach `main` in the same
  push, so no decision is ever made by commit 4 alone. The three pins in
  `tests/test_hard_filter_integration.py:129,645,658` change to `"hard-filter.v4"` (intended value
  change, not a weakening). The G-MO-T golden files hold no rule version (grep: no `hard-filter`
  in `tests/fixtures/evaluation/golden/`).

**Commit 5 — for IT profiles, a title language counts only with a role word in the title** (owner answer 2 + Q2):
- Role words: one module constant `_TITLE_ROLE_WORDS = re.compile(_ROLE_NOUNS_PATTERN.pattern.replace(r"dev\b", r"dev\b|lead"), re.I)`,
  i.e. exactly the existing, so far unused `_ROLE_NOUNS_PATTERN` (`principal_skill.py:243-256`:
  développeur/developer, ingénieur/engineer, programmeur/programmer, architecte/architect,
  technicien(ne), expert, spécialiste/specialist, consultant, dev) plus `lead` (needed for
  "Tech Lead Java / React"). The title is already lower-cased and stripped of accents (`_norm`).
- `_extract_tech_tokens_from_title` computes `has_role = _TITLE_ROLE_WORDS.search(title_norm) is not None`
  once, and the condition applies to **every language source** in it: the `_CORE_LANGUAGES` loop
  AND the `_FRAMEWORK_TO_LANGUAGE` loop (spring / spring boot / springboot → java, rails → ruby,
  flutter → dart). Why both: if only the first loop were gated, "Java / Spring Boot" would lose
  "java" there and get it back from "spring boot" in the second loop.
- Not gated, because they already require a role word next to the token: the "R" patterns
  (`principal_skill.py:349-362`) and the `.NET` compound pattern (`_NET_COMPOUND_TITLE_PATTERN`).
- Evidence (this exact rule applied on a scratch copy, not the worktree):
  `cd scratchpad/proto && <venv python> -m pytest -q -p no:cacheprovider tests/test_requirement_benchmark.py tests/test_hard_filter_profile_adaptability.py tests/test_hard_filter_robust.py tests/test_hard_filter_benchmark.py tests/test_ai_filter_benchmark_50.py tests/test_requirements_gate_llm_upgrade.py tests/test_hard_filter_integration.py tests/test_decision_evidence.py tests/test_explain.py tests/test_api_profile.py tests/test_g_mo_t_gate.py tests/test_evaluation_runner.py tests/test_rejection_safety_gate.py`
  → `478 passed, 2 skipped`. Direct calls of `detect_missing_principal_skills(title, ["python", "javascript"])`:
  ```
  Java / Spring Boot []            Spring Boot / Angular []         Responsable Go-to-Market []
  Développeur Spring Boot ['java'] Développeur Java ['java']        Tech Lead Java / React ['java']
  Ingénieur de développement Java ['java']  Rust Backend Engineer ['rust']  Technicien Assembly (H/F) ['assembly']
  ```
  So current IT results are kept, as the owner asked; titles with no role word no longer reject
  an IT profile. Only IT profiles reach this code (commit 4 turns the title path off for the others).

**Commit 6 — prompts and ADR 0029** (owner answer 3; orchestrator decision on the ADR):
- `src/ai/prompt.py`: in `build_job_understanding_prompt` and `build_prompt_v2` schema examples,
  keep field names; use mixed examples, e.g. `"required_skills": ["Excel", "CACES R489"]`,
  `"programming_languages": ["python"]`, `"tools": ["SAP", "AutoCAD"]`, `"technologies": ["aws"]`.
  `PROMPT_VERSION = "job_understanding_v2"`, and `Phase2Config.prompt_version` default
  (`src/ai/config.py:150-153`, docstring line 178) set to the same value, because the orchestrator
  passes `phase2_cfg.prompt_version` (`orchestrator.py:1182`) and the AI cache is keyed by prompt
  version (`src/ai/storage.py:115`), so v1 analyses are not reused for v2. The defaults
  `"job_understanding_v1"` in `src/ai/interfaces.py` (89, 111, 197, 349) and `src/ai/models.py:83`
  are replaced by `PROMPT_VERSION`. Note: with a profile the pipeline uses
  `PERSONALIZED_PROMPT_VERSION` and `build_personalized_matching_prompt`, whose schema has no
  examples — unchanged, no bump.
- `_LLM_EXTRACTION_PROMPT` (`extractor.py:181-191`): GOOD examples become mixed (keep "Python",
  "Kubernetes", "PostgreSQL", "SCADA", "UiPath", "SAP"; add "Excel", "Sage", "AutoCAD", "CACES R489");
  the category sentence also names "software/tools, technical certifications" so non-IT tools fit.
  This prompt has no version or cache (`extractor.py:482` formats it per call), so no bump.
- `config/presets/it.yaml` header comment (commit 4): document `requirements.technology_gate` and
  the copied-preset rule above.
- ADR 0029 (`docs/adr/0029-profession-agnostic-discovery.md:50-51`): replace "remain IT-shaped
  (inert for other titles)" with what is true after commits 4-6: the technology lexicons in
  `src/requirements` are used only for profiles whose line-of-work preset enables
  `requirements.technology_gate` (IT today), on the title, description and AI paths; an IT title
  language counts only with a role word; moving the word list into the preset is a separate
  follow-up issue; a preset copied from an older `it.yaml` must add `requirements.technology_gate: true` to
  keep the checks; the prompt examples are mixed across professions.

### Files/components affected
`config/presets/it.yaml`; `src/discovery/presets.py`; `src/requirements/extractor.py`;
`src/requirements/models.py`; `src/requirements/gate.py`; `src/requirements/principal_skill.py`
(commit 5); `src/pipeline/orchestrator.py`; `src/evaluation/runner.py`; `src/ai/prompt.py`;
`src/ai/config.py`; `src/ai/interfaces.py`; `src/ai/models.py`;
`docs/adr/0029-profession-agnostic-discovery.md`; tests below.
Callers checked: `detect_missing_principal_skills*` used only by `extractor.py`; `_CORE_LANGUAGES`
used by `extractor.py` and `KNOWN_TECHNOLOGIES` (Stats page, normalize fallback — unchanged);
`JobRequirements` fields used only in `src/requirements`; `llm_corroboration.py` only imports
`_norm`/`_user_knows_tech` (its `_GENERIC_NON_TECH_TOKENS` only prevents rejections; unchanged).

### Required changes
As in Proposed solution: commit 4 (switch on three paths + wiring), commit 5 (role word),
commit 6 (prompts, version, ADR). Expected size: ~90 changed non-test lines in total.
Commit 4's body copies the three-path audit of "Root cause" (issue AC1). All three commits end
with `Refs #266` (no auto-close): #266 is closed by the owner/orchestrator only after the AC2
follow-up issue exists (see the acceptance-criteria table below).

### Tests to add or modify (names + what they assert, which fail before the fix)
New `tests/test_principal_skill_profession_scope.py` (commit 4 unless stated):
- `test_non_it_profiles_are_not_rejected_for_reproduced_titles` — for the G-MO-T accountant,
  sales, warehouse and nurse profiles (`tests/fixtures/evaluation/datasets/g-mo-t-*/profile.yaml`),
  `RequirementExtractor(user_skills=..., technology_gate=technology_gate_applies(profile, ROOT/"config"))`
  + `HardConstraintGate(...)` pass "Go-To-Market Manager", "Technicien Assembly (H/F)",
  "Chargé de conformité SWIFT", "Comptable SAP", "Ruby Bar - Serveur", "Infirmier(e) - Clinique Java"
  with no `principal_skill` reason. **Fails before** (helper/argument absent; behaviour rejects).
- `test_non_it_profile_is_not_rejected_for_a_list_word_in_the_description` — the `repro_266_desc.py`
  case (skills "Soudure, Montage mecanique", title "Operateur de production", description repeating
  "assembly" with "principalement"/"obligatoire") with a non-IT profile → passes, no
  `mandatory_skill` and no `mandatory_secondary_skill` reason for "assembly". **Fails before**
  (`Job centers on 'assembly' (mandatory, principal)`).
- `test_ai_principal_technology_is_only_a_flag_for_non_it_profiles` — mock LLM (pattern `_llm_json`
  in `tests/test_requirements_gate_llm_upgrade.py:63`) answering
  `is_principal_tech_role: true, principal_technologies: ["SAP"]` for "Comptable SAP" whose
  description contains "SAP": with `technology_gate=False` the gate passes and its flags contain
  "AI named 'SAP' as the job's principal technology"; with `technology_gate=True` (IT profile) it is
  still rejected with `principal_skill` (today's behaviour). **Fails before** (rejected in both).
- `test_it_profiles_keep_all_technology_checks` — sysadmin G-MO-T profile: helper returns `True`;
  "Développeur Rust" is rejected by the title path, and a description with repeated
  "principalement Rust" for a neutral title is still rejected by the description path.
- `test_the_evaluation_runner_uses_the_profile_preset` — `run_decisions` (as in
  `tests/test_decision_evidence.py:30`) on a two-offer in-memory dataset with the accountant profile
  ("Comptable SAP") → not rejected by `principal_skill`. **Fails before.** Checks the production
  wiring, not only the class; the orchestrator wiring is the same one-line call and is covered by
  the full suite plus code review.
- `test_a_bundle_strategy_keeps_it_technology_checks` — a tmp folder holding only copies of
  `config/filters.yaml` and `config/scoring.yaml` (what a strategy bundle holds); `run_decisions`
  with `StrategyRef(config_dir=<tmp>)` and the G-MO-T sysadmin profile (IT, no Rust) on
  "Développeur Rust" → rejected with `principal_skill`. **Fails without the presets fallback.**
- `test_preset_flag_is_parsed` — `load_presets(ROOT/"config")`: the IT preset has
  `technology_gate is True`; a preset file without the key (tmp config dir) gives `False`.
- Commit 5: `test_a_title_language_counts_only_with_a_role_word` — skills `["python", "javascript"]`:
  "Java / Spring Boot", "Spring Boot / Angular" and "Responsable Go-to-Market" give no mismatch;
  "Développeur Java", "Développeur Spring Boot" (framework path → `java`), "Ingénieur de
  développement Java", "Tech Lead Java / React" still give `java`. **Fails before** for the first
  three titles.
- Commit 6: vocabulary test `test_prompts_use_mixed_examples` — `_LLM_EXTRACTION_PROMPT` contains
  "Excel", "CACES" and "Python"; `build_job_understanding_prompt("x")` contains "Excel" and "SAP" and
  still the field names `programming_languages`, `frameworks`, `tools`, `technologies`. **Fails before.**
- Commit 6: modify `tests/test_phase2.py::test_prompt_version` (line 681) to
  `== "job_understanding_v2"` — an intended pinned value change (owner: bump the version), not a
  weakening. `tests/test_requirements_gate_llm_upgrade.py:454-458` keeps passing unchanged (its
  GOOD examples are kept).
Regression suites run at each #266 commit, unchanged except the three `hard-filter.v4` pins of
`test_hard_filter_integration.py` (commit 4) and the `test_phase2.py` version pin (commit 6): `tests/test_requirement_benchmark.py`,
`test_hard_filter_profile_adaptability.py`, `test_hard_filter_robust.py`, `test_hard_filter_benchmark.py`,
`test_ai_filter_benchmark_50.py`, `test_requirements_gate_llm_upgrade.py`, `test_hard_filter_integration.py`,
`test_decision_evidence.py`, `test_explain.py`, `test_api_profile.py`, `test_g_mo_t_gate.py`,
`test_evaluation_runner.py`, `test_rejection_safety_gate.py`, `test_phase2.py`,
`test_phase2_profile_injection.py`, `test_ai_benchmark.py`; then the full `-m "not network"` suite.
If `tests/test_g_mo_t_gate.py::test_no_decision_moved_against_the_baseline` (line 52) fails, the implementer stops and reports
the moved decisions (A.4) instead of re-recording the golden.

### Migration / compatibility
Config: additive optional preset key (default off). Consequence: a preset without the key —
a user-edited copy of `it.yaml` made before this change, or a custom preset copied from an older
`it.yaml` — leaves technology checks off for its profiles (the installer never overwrites an
existing preset, `FindYourJob.iss:90`). Only `v1.0.0` is released and it had no presets, so no
installed user is affected today; the rule is documented in the `it.yaml` header ("a preset that
must keep technology checks needs `requirements.technology_gate: true`") and in ADR 0029. Profiles: non-IT profiles stop getting
technology-list rejections and penalties on the title and description paths, and AI-claimed
principal technologies become flags (owner-approved). No DB or API change (`JobRequirements` is
internal). AI cache: v1 job-understanding analyses are recomputed under v2 when AI is on (only the
no-profile path uses that version). An environment that sets `PHASE2_PROMPT_VERSION=job_understanding_v1`
explicitly keeps the v1 tag (documented behaviour of the env var).

### Regression risks
- IT profiles: commit 4 changes nothing for them (G-MO-T sysadmin and the synthetic IT suites
  guard it); commit 5 loosens only titles without any role word (prototype: no existing test moves).
- Skills-only IT profiles (no domain resolving to the IT preset) lose all three checks — accepted
  by the owner (Q3); such offers are still scored.
- A non-IT offer that truly requires a tool (e.g. "SAP obligatoire" for an accountant) is no longer
  rejected; it is still scored and the AI claim appears as a flag — accepted ("look for all the job").
- Strategy bundle folders without `presets/`: handled by the `DEFAULT_CONFIG_DIR` fallback (F2 test).
- AI on, non-IT profiles: how often the requirements LLM is called changes. `should_run_llm`
  (`extractor.py:821-838`) skips the call when the heuristic already found principal mismatches
  (now always empty for non-IT → more calls on texts with technical cues) and calls it for
  low-centrality list words with a snippet (now never produced for non-IT → fewer calls). Latency
  only; its results still cannot reject (AI path above).

### Acceptance criteria
- For a non-IT profile, none of the three paths rejects an offer for a list word (title,
  description, AI), checked through the production construction path (evaluation runner) and the
  extractor + gate.
- IT profiles keep all three checks; current IT test results and G-MO-T goldens unchanged.
- Role-word rule for IT titles in place (commit 5).
- Prompts mixed, `job_understanding_v2`, field names kept; ADR 0029 sentence corrected.

Issue #266's own acceptance criteria → status after this batch (no commit closes #266; commits
4-6 use `Refs #266`; the owner/orchestrator closes it once the AC2 follow-up issue exists):

| Issue AC | Status | How / why |
|---|---|---|
| AC1 "Audit lists which of these can affect a decision for a non-IT profile" | Met | "Root cause" §1-3 of this section (title, description, AI paths; `llm_corroboration._GENERIC_NON_TECH_TOKENS` only prevents rejections; `KNOWN_TECHNOLOGIES` feeds the Stats page and normalization, never a rejection), copied into commit 4's body so it lives on `main`. |
| AC2 "Vocabulary moved to presets/config where it applies only to matching profiles" | Deferred by the owner to a separate follow-up issue (draft in A.7) | The vocabulary now *applies* only to matching (IT-preset) profiles (commit 4); the word list itself stays in `src/requirements` (owner: "keep in code now"); moving it into `config/presets/it.yaml` is the drafted follow-up issue. |
| AC3 "A test fails on profession-specific vocabulary in src/" | Met as reinterpreted by the orchestrator ("tests = behaviour test … + targeted vocabulary test on the gate lists/prompt examples") | `test_non_it_profiles_are_not_rejected_for_reproduced_titles`, `test_non_it_profile_is_not_rejected_for_a_list_word_in_the_description`, `test_ai_principal_technology_is_only_a_flag_for_non_it_profiles`, `test_prompts_use_mixed_examples`. The literal form (a test that fails while any IT word list is in `src/`) only becomes possible with the AC2 follow-up issue and moves there with it. |
| AC4 "G-MO-T goldens unchanged unless the owner approves a change" | Met | `tests/test_g_mo_t_gate.py::test_no_decision_moved_against_the_baseline` must pass at every #266 commit; stop-and-report rule in "Tests". |

### Out of scope / follow-ups
Drafted here only; the owner creates issues (CLAUDE.md §11.2: "Out-of-scope findings: report them to the user as proposed issues"; list in A.7):
- Draft issue "Move the IT technology list to `config/presets/it.yaml`" (#266 AC2, owner: separate follow-up issue; A.7).
- Draft issue "Tag description skills per line of work" — `extract_known_technologies` (normalize
  fallback) tags IT words from descriptions for every profile (owner: separate issue).
The optional LLM eligibility gate is not touched.

## #325 — `/api/dashboard` takes ~21 s with ~6,600 stored offers

### Problem statement
`/api/dashboard`, polled every 5 s by the Dashboard, takes seconds to tens of seconds once the
database holds thousands of offers. The same cost hits `/api/jobs/count`, `/countries` and `/list-status`.

### Evidence (commands + output)
`API_ALLOWED_HOSTS=testserver API_SAME_USER_ONLY=0 PYTHONPATH=$PWD <venv python> scratchpad/inv/bench325b.py 7000`
(temporary DB, 7,000 offers with realistic payloads, 3 completed runs; this container):
```
db MB 131.207168
dashboard paged (current): 7.43s listed_total=7000
count min_tier=relevant (also on dashboard page): 2.83s {'count': 2873}
dashboard single pass (experiment): 0.97s listed_total=7000
```
Prototype of the proposed change on a scratch copy (`scratchpad/bench_proto.py 7000`, same seed):
```
/api/dashboard                       0.33s 7000   (second call 0.17s)
/api/jobs/count                      0.23s 7000
/api/jobs/count?min_tier=relevant    0.26s 2873
/api/jobs/countries                  0.18s 7000
/api/jobs/list-status                0.29s 7000
/api/jobs?limit=50                   0.46s 50
```
Same numbers as before (7000 / 2873). The 27 test files that call these endpoints passed on the
prototype (389 passed).

### Root cause
`_all_listed` (`src/api/routes/jobs.py:531-544`) calls `list_jobs` page by page (500 per page).
Each `list_jobs` call recomputes the whole listed set — weak-evidence flags over every score of the
run (`get_jobs_for_run(limit=-1)`), `_restored_ids`, `_merge_by_score`, then
`_get_jobs_filtered(limit=None)` with `SELECT *` and `Job.from_dict` of every row — and only then
slices one page and converts it to `JobDetailOut`. 7,000 offers → 15 full passes per count;
the dashboard does it once more for its own count.

### Classification & severity
Performance. P2. Medium regression risk (shared list code) — mitigated by parity tests.

### Proposed solution
Behaviour-preserving restructuring (`perf(api)` commit):
1. Extract the body of `list_jobs` that builds the ordered, filtered job list (lines 280-424
   today) into `_listed_jobs(request, *, <same filters>, page: tuple[int, int] | None, columns: tuple[str, ...] | None) -> _Listing`,
   where `_Listing` is a small dataclass (`jobs`, `latest_run_id`, `run_scoped`, `list_state`, `off_sources`).
   `page=None` returns every listed job; `page=(offset, limit)` returns exactly today's page:
   the three slicing sites (`fts_matches[...]`, `raw[...]`, `filtered[...]`) slice only when a page is
   given, and the no-run fallback keeps its SQL `LIMIT/OFFSET` (and its 5,000-row cap with a department).
   In that no-run, no-department branch (`jobs.py:428-432`, today `limit=limit, offset=offset`),
   `page=None` passes `limit=None, offset=0` (`_get_jobs_filtered` then adds no `LIMIT`) and a page
   passes `limit=page[1], offset=page[0]` — exactly today's values.
2. `list_jobs` = `_listed_jobs(..., page=(offset, limit))` + today's score fetch, `JobDetailOut`
   conversion, Save/Hide/source-off flags and fallback sort (unchanged code, the sort condition now
   reads `run_scoped`).
3. `_all_listed(request, **filters)` = `_listed_jobs(..., page=None, columns=_COUNT_COLUMNS).jobs`:
   one pass, and the light `SELECT id, source, countries, location, status, content_hash, remote, discovered_at`
   instead of `SELECT *` (no description/raw payload parsing). Its consumers only read `id`,
   `countries` (facets) and `len()` (`jobs.py:525, 566-575, 659-664`, `dashboard.py:46`) — all present.
   `_get_jobs_filtered` gets a keyword-only `columns: tuple[str, ...] | None = None` argument
   (`None` = `SELECT *`), so every existing call — including the direct calls in
   `tests/test_ranking_correctness.py:702-761` — is unchanged.
   The FTS path (`q`) keeps `search_jobs(q, limit=2000)` with full rows (already capped).
4. No caching (owner). No frontend "…" fallback: the owner made it conditional on the count still
   being slow; measured 0.17-0.33 s here, so even ~3× slower hardware stays under 1 s.

### Files/components affected
`src/api/routes/jobs.py` (`list_jobs`, `_all_listed`, `_get_jobs_filtered`, new `_listed_jobs`);
tests `tests/test_job_list_api.py`. Callers checked: `/api/dashboard`, `/api/jobs/count`,
`/api/jobs/countries`, `/api/jobs/list-status` (via `_all_listed`); `GET /api/jobs` (via `list_jobs`).
`dashboard.py` unchanged.

### Required changes
As above; `_COUNT_COLUMNS` documented as "the columns the count/facet/status consumers read".
Expected diff ~60 changed non-test lines (mostly the move into `_listed_jobs`).

### Tests to add or modify (names + what they assert, which fail before the fix)
In `tests/test_job_list_api.py` (existing `api` fixture, temporary DB):
- `test_counting_the_list_computes_it_once` — seed 1,200 offers in one completed run; wrap
  `src.api.routes.jobs._get_jobs_filtered` with a counting spy; `GET /api/dashboard`,
  `/api/jobs/count`, `/api/jobs/countries`, `/api/jobs/list-status` each call it exactly once.
  **Fails before** (3 calls each: pages of 500, 500, 200). Counts calls, not wall time (owner/orchestrator: no timing test).
- `test_counts_equal_the_pages_across_filters` — same 1,200 offers with mixed sources/countries/
  departments, some hidden/saved, a source off, some below `relevant`; for each filter set
  (none; `min_tier=relevant`; `source`; `country`; `department` with `country=France`;
  `q`; `saved_only`; `include_hidden`) the `/count`, `/countries.total` (`country` left out there),
  `/dashboard.listed_total` (no filters) and `/list-status.listed` (no filters) equal the number of
  ids from paging `GET /api/jobs?limit=500` to the end, and `/countries` facets equal the facets
  computed from those pages. Passes before and after (parity guard for "no change to the numbers").
- `test_no_run_fallback_counts_every_offer` — DB with offers and no completed run: count equals the
  pages' total (fallback path, `discovered_at` order).
- Existing `tests/test_job_list_api.py`, `test_jobs_tier_visibility.py`, `test_departments.py`,
  `test_weak_evidence_lanes.py`, `test_job_list_persistence.py`, `test_run_summary_labels.py`,
  `test_exposure_and_hidden.py`, `test_source_enablement.py`, `test_ranking_correctness.py` pass unchanged.
Benchmark recorded (not a test): rerun `bench325b.py 7000` / `bench_proto.py 7000` after the commit,
numbers in the commit body.

### Migration / compatibility
None (no API, schema or response change).

### Regression risks
A page differing from today's page: guarded by the parity test and the unchanged existing tests.
Light Job objects leaking into a consumer that reads other fields: only `_all_listed` uses them; its
four consumers read `id`/`countries`/`len` (checked).

### Acceptance criteria
- Slow part named: per-page recomputation of the listed set (+ full-row loading).
- `/api/dashboard` < 2 s on a temporary 7,000-offer DB (benchmark recorded in the commit body).
- Same numbers from all four endpoints (parity tests).

### Out of scope / follow-ups
`GET /api/jobs` itself still loads every listed row with `SELECT *` per page (0.46 s here) —
propose an issue only if it shows up as slow.

## #283 — Dashboard may show "Running…" 10–20 s after a run ended (fixed after #325)

### Problem statement
After a run ends, the Dashboard's Run button may keep saying "Running…" (and stay disabled) for
10-20 s, so the user believes the search is still going.

### Evidence (commands + output)
Code reading at `65a0aed`:
- Backend: `get_dashboard` reads `runner.is_running()` and `runner.current_run_id()`
  (`src/api/routes/dashboard.py:34-35`) *before* computing the listing count (`dashboard.py:46`),
  which took 7.43 s on 7,000 offers (#325 evidence, `bench325b.py 7000`). A run that ends during
  those seconds is still reported as running in that response.
- Frontend: the Run button label is `isAlreadyRunning ? t('dashboard.run.running') : …`
  (`frontend/src/pages/Dashboard.tsx:561`) with
  `isAlreadyRunning = currentRun?.status === 'running' || d.is_running` (line 524). `d` is the
  `['dashboard']` query, refetched every 5 s (`refetchInterval: 5000`, line 487). The live event
  stream (`usePipelineEvents`, line 489) gets `pipeline.completed` / `pipeline.failed` at once,
  but nothing refetches the dashboard then, so the stale `d.is_running` keeps the button on
  "Running…" until the next poll.
- After #325 (prototype numbers, #325 Evidence) the response takes 0.17-0.33 s, so the backend part
  shrinks to < 0.4 s, but the 5 s poll alone still allows ~5.4 s, above #283's "within 2 s".
- Runner order (found by the Red Team, round 1): `PipelineRunner` publishes `pipeline.completed` /
  `pipeline.failed` (`src/api/runner.py:224,228`), then still runs the retention sweep (`:230-243`),
  `ops_monitor.after_run` (`:246-250`) and the staged-source finalize (`:262-278`), and only then
  clears `_current_run_id` (`:280-281`), which is what `is_running()` reads (`:142-144`). So a
  dashboard request sent right when the end event arrives usually still gets `is_running: true`;
  one refetch on the event is not enough.

### Root cause
(1) The run state is read before the slow listing (`dashboard.py:34-35` vs 46). (2) The dashboard
query is not refetched when the event stream reports the end of the run (`Dashboard.tsx:487-524`).
(3) The end event is published before the runner frees its slot (`runner.py:224-228` vs `280-281`),
so the server keeps answering `is_running: true` for the length of the post-run work.

### Classification & severity
Bug (UI freshness). P3. Low risk.

### Proposed solution
Owner Q4: "Yes, small extra fix" — two commits after #325:
- **Commit 8 (backend):** in `get_dashboard`, compute `listed_total` first, then read
  `runner.is_running()` and `runner.current_run_id()` last, just before building `DashboardOut`,
  so the answer describes the run state at the moment it is sent. No other change (same fields,
  same values when nothing changes during the request).
- **Commit 9 (frontend), adaptive refetch** (Red Team round-1 fix, chosen by the orchestrator):
  1. In `Dashboard.tsx`, call `usePipelineEvents()` *before* the `['dashboard']` `useQuery`
     (today it is called after it, line 489 vs 483), so the query options can read `liveEvent`.
  2. `refetchInterval` becomes a function (React Query 5, `frontend/package.json:15`, accepts
     `(query) => number | false`):
     `query => (liveEvent && liveEvent.status !== 'running' && query.state.data?.is_running && query.state.data?.current_run_id === liveEvent.run_id) ? 500 : 5000`.
     In words: once the event stream says *this* run ended but the server still says it is running
     *that same run*, ask again every 0.5 s; otherwise keep the 5 s poll. The `run_id` comparison
     keeps the fast poll from firing for a different run (e.g. a new run already started).
  3. A `useEffect` on `liveEvent?.run_id` / `liveEvent?.status`: when the status becomes `completed`
     or `failed` (the two terminal values of `PipelineEvent.status`, `frontend/src/api/core.ts:13`),
     `queryClient.invalidateQueries({ queryKey: ['dashboard'] })` (the `queryClient` exists at
     line 482) — an immediate first check.
  Result: "Running…" disappears at most ~0.5 s + one response (< 0.4 s after #325) after the runner
  frees its slot. When the event stream is disconnected, the 5 s poll is the fallback (unchanged).
  Why not trust the end event alone (hide "Running…" as soon as it arrives): during the post-run work
  the runner still refuses a new run (`start_run` → HTTP 409, `src/api/routes/pipeline.py:83`), so
  the button would be enabled while a click fails.
- **Timing to record (commit 9's body):** a scratch script (not committed) on the 7,000-offer bench
  DB (`bench325b.py` seeding) starts `PipelineRunner.start_run()` with `src.api.runner.run_pipeline`
  patched to return a minimal result at once, wraps `PipelineRunner._publish_event` to stamp the
  terminal event (`time.perf_counter()`), and polls `runner.is_running()` every 10 ms to stamp the
  release; report the median of 5 runs of "end event → slot released" and the resulting worst case
  (that delay + 0.5 s + one `/api/dashboard` response). If the delay alone exceeds 1.5 s, the
  implementer reports it instead of claiming #283's 2 s (the post-run work is then the cause, out of
  this fix).

### Files/components affected
`src/api/routes/dashboard.py`; `frontend/src/pages/Dashboard.tsx`; tests
`tests/test_job_list_api.py` and new `frontend/src/pages/__tests__/Dashboard.runEnd.test.tsx`.
Consumers checked: `DashboardOut` fields unchanged; `usePipelineEvents` unchanged (only its call
moves up in `Dashboard.tsx`).

### Required changes
As in Proposed solution (~12 changed non-test lines).

### Tests to add or modify (names + what they assert, which fail before the fix)
- Commit 8: `tests/test_job_list_api.py::test_dashboard_reads_the_run_state_last` — with the `api`
  fixture, replace `app.state.runner` (via `monkeypatch.setitem(app.state._state, "runner", …)`, the
  fixture's own pattern, `tests/conftest.py:205-233`) by a fake whose `is_running()` returns its
  `running` attribute and `current_run_id()` returns `"r1"` while running, else `None`; wrap
  `src.api.routes.jobs._all_listed` so that it sets `running = False` (the run ends during the
  listing) and then calls the real function. `GET /api/dashboard` → `is_running is False`,
  `current_run_id is None`. **Fails before** (both read first → `True`, `"r1"`).
- Commit 9: `Dashboard.runEnd.test.tsx` › `it('keeps checking quickly until the server says the run is over')`
  — models the real order: event first, slot released later.
  - axios mocked with a routes table like `Settings.test.tsx:9-40`; other routes answer minimal
    data or 404. `../../hooks/usePipelineEvents` mocked with `vi.mock` to return a `liveEvent` the
    test controls. Fake timers: `vi.useFakeTimers({ shouldAdvanceTime: true })`.
  - Start: `GET /dashboard` answers `is_running: true, current_run_id: 'r1'`, no live event → the
    button reads "Running…".
  - Set the mocked `liveEvent` to `{ type: 'pipeline.completed', status: 'completed', run_id: 'r1', … }`
    and rerender, *while the route still answers `is_running: true`* (the runner is still doing
    its post-run work): the immediate refetch still says running.
  - Only after that refetch has been served (count the calls), switch the route to
    `is_running: false, current_run_id: null`; advance timers by 600 ms → a third request is made
    and the button no longer reads "Running…". Total simulated time from the event < 2 s.
  - **Fails before** (no refetch on the event, next poll only at 5 s); a single-refetch
    implementation also fails (the refetch it makes still sees `is_running: true`).
- Commit 9: same file › `it('keeps the 5 s poll when no run just ended')` — no live event,
  `is_running: false`: advancing 600 ms makes no new dashboard request (the fast poll is limited
  to the run-end window).
- `npm run lint`, `npx tsc -b`, `npm test` in `frontend/`; the #325 tests still pass.

### Migration / compatibility
None (no contract change).

### Regression risks
A few extra dashboard requests (every 0.5 s) only between a run's end event and the server's
release of the run, each < 0.4 s after #325. A `failed` event behaves the same, which is wanted
(the button must come back after a failure too).

### Acceptance criteria
- `/api/dashboard` reports the run state read after the listing (test).
- With the event stream connected, "Running…" disappears within ~0.5 s plus one response after the
  runner frees its slot (vitest with the real event order).
- Timing recorded in commit 9's body (end event → release, and worst case); within #283's 2 s, or
  reported if the post-run work alone is longer.
- `Closes #283` in commit 9's body.

### Out of scope / follow-ups
None.

---

## Part C — Commits and checks

| # | Commit (Conventional) | Body ends with |
|---|---|---|
| 0 | `docs(automation): add the integration plan of batch 2026-12-02` (this file only) | `Refs #324, #274, #268, #266, #325, #283` |
| 1 | `fix(frontend): show a frozen source as paused, keep its reason key` (with the `SourceStats.reason_key` field) | `Closes #324` |
| 2 | `fix(pipeline): give a breaker pause a translatable key and its last error` | `Closes #274` |
| 3 | `fix(storage): delete duplicate orphan decisions once, after a backup` | `Closes #268` |
| 4 | `fix(requirements): apply technology checks only to IT-preset profiles` (title, description and AI paths; rule version `hard-filter.v4`) | `Refs #266` |
| 5 | `fix(requirements): count a title language only with a role word` | `Refs #266` |
| 6 | `fix(ai): use mixed examples in the prompts, correct ADR 0029` (prompt version bump) | `Refs #266` (no auto-close; #266 closed by the owner/orchestrator once the AC2 follow-up issue exists) |
| 7 | `perf(api): compute the listed offers once per count` | `Closes #325` |
| 8 | `fix(api): read the run state after counting the dashboard list` | `Refs #283` |
| 9 | `fix(frontend): poll the dashboard quickly until a finished run is released` (timing in the body) | `Closes #283` |

Every commit: explicit `git add <paths>`, LF checked with `git ls-files --eol`, tests in the same
commit. Checks per commit: targeted pytest files named in each section; frontend commits (1, 2, 9):
`npm ci` once (no `node_modules` in the worktree yet), then `npm run lint`, `npx tsc -b`,
`npm test` in `frontend/`; commits 3, 4, 5, 6, 7 (shared code / medium risk) also
`python -m pytest -m "not network" -q`. `ruff check` / `mypy` advisory on touched lines.
Baseline at `65a0aed` (this container): the 9 targeted backend files of #324/#274/#268/#266/#325
pass (299 passed). Known local-only failure: `tests/test_upgrade_config_migration.py` v1-fixture
hash tests under `core.autocrlf=true` (Windows) — not a regression.


## Red Team verdict — round 1 (plan)

VERDICT: REQUEST_CHANGES
MODE: plan
ISSUE: #324, #274, #268, #266, #325, #283
- #324: APPROVE (only low findings F5, F13)
- #274: APPROVE (only low finding F6)
- #268: APPROVE (only low finding F11)
- #266: REQUEST_CHANGES (F1 high, F2 high, F4 medium; low F7–F10, F14, F15)
- #325: APPROVE (only low finding F12)
- #283: REQUEST_CHANGES (F3 high)
ROUND: 1
PLAN_SHA256: e9b723e1cd430aead10c774483f109f7c7d185ba94a4a54b9628b92384f798dd (matches the hash I was given)
REVIEWED_SHA: 65a0aede9c99651a09cabf91cd78b4f98fad8f50

The worktree origin is `https://github.com/ItackFPS/Find-Your-Job-With-AI-Public`. `src` imports from the worktree. I was given only the plan and the environment notes; no implementer reasoning reached me.

## What I understood
**Problem:**
- **#324:** While collection is frozen, Settings › Sources says "Collectée". The Dashboard and Pipeline pages show the freeze reason in English, because `SourceStats` drops `reason_key`.
- **#274:** A circuit-breaker pause row has only free English text and no key, so it reaches the French UI in English. Settings also shows the pause twice.
- **#268:** Databases from before #201 still hold accepted decisions and scores under an id that has no `jobs` row, although a stored row with the same source and content hash exists.
- **#266:** A hard-coded IT word list (`_CORE_LANGUAGES`) rejects normal non-IT titles ("Comptable SAP", "Go-To-Market Manager") for every profile, on three paths: title, description and AI. The AI prompts only give IT examples.
- **#325:** `_all_listed` re-runs the whole listing for every page of 500, so `/api/dashboard` and the count endpoints take seconds.
- **#283:** After a run ends, the Run button keeps saying "Running…" until the next 5 s poll.

**Plan, in order:**
1. #324: add `reason_key` to `SourceStats`; label a configured but not-allowed source "En pause".
2. #274: the paused row gets `reason_key=breaker_paused` and `last_failure_reason`; the UI shows a French plural sentence plus "Dernière erreur : <raw text>"; Settings hides the duplicate.
3. #268: a one-shot startup migration takes a labelled backup, then deletes accepted orphan decisions (and their scores) whose source and content hash match a stored row; it is recorded under a marker.
4. #266:
   - Commit 4: a preset flag `requirements.technology_gate` and a helper `technology_gate_applies`; `RequirementExtractor(technology_gate=…)` turns off the title, description and AI rejection paths for non-IT profiles.
   - Commit 5: for IT profiles, a title language counts only when the title also contains a role word.
   - Commit 6: mixed prompt examples, `job_understanding_v2`, ADR 0029 fix.
5. #325: one `_listed_jobs` pass with light columns for the counts.
6. #283: the backend reads the run state after the listing; the frontend refetches the dashboard on `pipeline.completed` / `pipeline.failed`.

## Findings
- **F1** · kind: bug · severity: high · issue: #266 (commit 5) · where: plan #266 "Commit 5", test `test_a_title_language_counts_only_with_a_role_word`, A.6 Q2
  - **Evidence:**
    - The plan keeps the framework mapping unchanged and says "Java / Spring Boot" will no longer reject.
    - But `_extract_tech_tokens_from_title` (`src/requirements/principal_skill.py:365-379`) maps `spring` / `spring boot` → `("java", {"java"})` and appends it whenever it is not already in `found`.
    - Once the main loop drops "java" for lack of a role word, the framework loop adds java back. So "Java / Spring Boot" is still a mismatch, and the planned test fails as written.
    - The prototype (`scratchpad/proto/src/requirements/principal_skill.py` diff) gates only the main loop (`and _cached_search(role, title_norm)` at line 351). Its `repro_q2.py` has no Spring/Java title. No existing test has a framework-only title (grep for spring/flutter/rails in the gate suites: none).
    - The prototype also used its own `_ROLE_WORDS` regex (consultante, ingénieure, lead…), not "`_ROLE_NOUNS_PATTERN` + lead". So the "478 passed" evidence is for a different word list than the plan specifies.
  - **Fix (paste into Commit 5):**
    > "The role-word condition applies to every language source in `_extract_tech_tokens_from_title`: the `_CORE_LANGUAGES` loop AND the `_FRAMEWORK_TO_LANGUAGE` loop (spring/spring boot/springboot/rails/flutter). It does not apply to the R patterns or the .NET compound pattern, which already require a role word. The role-word regex is exactly `_ROLE_NOUNS_PATTERN` plus `lead`, defined once as `_TITLE_ROLE_WORDS` and used for both loops. Add to the test: 'Spring Boot / Angular' (no role word) gives no mismatch; 'Développeur Spring Boot' still gives `java`. Re-run the 13 gate/evaluation files with this exact regex and record the count."

    Alternatively, keep the framework mapping ungated and replace "Java / Spring Boot" with a title that has no framework token. Either way, the plan must say which.
- **F2** · kind: bug · severity: high · issue: #266 (commit 4) · where: plan "Production callers pass the helper's value … `src/evaluation/runner.py:171` (`strategy.config_dir`)" and Regression risks "custom strategy config_dir without presets/ … Noted."
  - **Evidence:**
    - Lab strategy bundles contain only `filters.yaml`, `scoring.yaml` and `overrides.json` (`src/lab/bundle.py:1-4`, `src/decisions/bundle_format.py:16`).
    - `run_experiment` evaluates the candidate with `config_dir=<bundle_dir>` (`src/lab/experiment.py:206`).
    - `_base_config` uses the active bundle dir as the baseline (`src/lab/__main__.py:117-124`).
    - In those dirs `load_presets(bundle_dir)` returns `()` (`presets.py:146-150`), so `technology_gate_applies` is False. IT-profile replays (synthetic-ai-filter-50 resolves to `['it']` per the plan) then lose all three technology checks, while production (orchestrator, `config/`) keeps them.
    - Result: replays and lab experiments no longer match production. A candidate bundle compared against a `config/` baseline shows spurious "fewer rejections", which can mislead promotion.
    - Existing tests will not catch it: `tests/test_lab_promotion_authority.py:43-45` builds a baseline from only filters+scoring, so both sides silently lose the checks.
  - **Fix (paste):**
    > "Presets are not part of a strategy bundle (BUNDLE_FILES = filters.yaml, scoring.yaml), so the evaluation runner reads presets from `strategy.config_dir/presets` when that folder exists, else from `DEFAULT_CONFIG_DIR` (`src/discovery/presets.py:28`). Domain keywords still come from `strategy.config_dir/filters.yaml`. Implement as `technology_gate_applies(profile, config_dir, presets_dir=None)`. New test `test_a_bundle_strategy_keeps_it_technology_checks`: build a tmp dir with only `config/filters.yaml` + `scoring.yaml`, run `run_decisions` with `StrategyRef(config_dir=<tmp>)` on an IT profile without Rust → 'Développeur Rust' is rejected with `principal_skill`. Fails with the plan as written."
- **F3** · kind: bug · severity: high · issue: #283 · where: plan #283 Root cause / Commit 9 / Acceptance criteria
  - **Evidence:**
    - `PipelineRunner` publishes `pipeline.completed` / `pipeline.failed` at `src/api/runner.py:224,228`. After that it still runs the retention sweep (`:230-243`), `ops_monitor.after_run` (`:246-250`) and the staged-adapter finalize (`:262-278`).
    - It only clears `_current_run_id` at `:280-281`, and `is_running()` reads that field (`:142-144`).
    - So the refetch that commit 9 triggers on the terminal event races the runner and will usually get `is_running: true`. `isAlreadyRunning = currentRun?.status === 'running' || d.is_running` (`Dashboard.tsx:524`) then keeps "Running…" until the next 5 s poll, which is the bug #283 describes.
    - The planned vitest switches the route to `is_running:false` before emitting the event, which is the opposite of the real order, so it passes without proving the fix.
    - #283's acceptance criterion "shown fixed … with timings" is never measured.
  - **Fix (paste into Commit 9):**
    > "The terminal SSE event is published before the runner frees its slot (`runner.py:224-228` vs `280-281`), so one refetch is not enough. The dashboard query uses `refetchInterval: (query) => (liveEvent && liveEvent.status !== 'running' && query.state.data?.is_running && query.state.data?.current_run_id === liveEvent.run_id) ? 500 : 5000`, plus the immediate invalidate on the terminal event. Test `it('keeps checking quickly until the server says the run is over')`: the dashboard route answers `is_running: true` for the first refetch after the `pipeline.completed` event and `false` from the next one → the button leaves 'Running…' within 2 s with fake timers. Record a timing: log the time between the publish at `runner.py:228` and the release at `:281` on a test run, in the commit body."

    Alternative (owner choice): trust the terminal live event for the same `run_id`, and handle the brief 409 if the user clicks Run during clean-up.
- **F4** · kind: required-change · severity: medium · issue: #266 · where: Part C commit 6 "Closes #266"; #266 Acceptance criteria
  - **Evidence:** Issue #266's acceptance criteria are:
    - AC2: "Vocabulary moved to presets/config where it applies only to matching profiles". Not done: the owner deferred it (A.5).
    - AC3: "A test fails on profession-specific vocabulary in src/". The planned `test_prompts_use_mixed_examples` only checks the prompts; the `_CORE_LANGUAGES` list stays in `src/`.
    - AC1: "Audit lists…". The audit sits in the plan only.
  - **Fix:** add an "Issue acceptance criteria → status" table:
    - AC1: met by Root cause §1-3 plus the `llm_corroboration` / `_LANGUAGE_FAMILIES` notes; also copy it into the commit body.
    - AC2: deferred by the owner, follow-up issue "Move the IT technology list to config/presets/it.yaml".
    - AC3: reinterpreted by the orchestrator as the gate-list/prompt tests; name them.
    - AC4: goldens guard.

    State who drafts the follow-up issues (CLAUDE.md §11.2: draft, the owner creates them). Either keep "Closes #266" with that explicit waiver quoted, or use "Refs #266".
- **F5** · kind: completion · severity: low · issue: #324 · where: test `it('says a frozen source is paused, not collected')`
  - **Evidence:** the helper `collection({allowed:true})` overrides only the `indeed` entry (`Settings.test.tsx:182-187`). Indeed has `collected:false`, so it shows "Not collected"; France Travail web stays `allowed:false`.
  - **Fix:** "For the allowed case, set `routes['GET /collection/status']` to a collectors list where `france_travail_web` has `allowed: true`, and assert 'Collected' on the 'France Travail (website)' item. Bundesagentur (absent from the collectors list) keeps 'Collected' (collector undefined)."
- **F6** · kind: completion · severity: low · issue: #274 · where: Files affected
  - **Evidence:** `Dashboard.tsx:220-228` and `Pipeline.tsx:72-80` declare local `SourceRow` interfaces, and the rows are spread from `SourceStats` (`Dashboard.tsx:242-243`, `Pipeline.tsx:95`).
  - **Fix:** "Add `paused_until?`, `consecutive_failures?`, `last_failure_reason?` to `api/types.ts` `SourceStats` and to both local `SourceRow` interfaces."
- **F7** · kind: completion · severity: low · issue: #266 · where: Tests, last paragraph
  - **Evidence:** there is no test named `test_golden_decisions_unchanged`; the real one is `tests/test_g_mo_t_gate.py::test_no_decision_moved_against_the_baseline` (line 52).
  - **Supporting check:** all six golden files have `"flags": []` on all 72 decisions and contain no `principal_skill` / `mandatory_skill` text, so commit 4 should not move them.
  - **Fix:** correct the test name.
- **F8** · kind: completion · severity: low · issue: #266 · where: commit 4 "`JobRequirements` … used only inside `src/requirements` — checked with grep"
  - **Evidence:** `src/ai/eligibility.py:44,56,271,312` reads `JobRequirements` (education and experience only).
  - **Fix:** "Read also by `src/ai/eligibility.py` (education/experience fields only); the new field is additive and harmless there."
- **F9** · kind: completion · severity: low · issue: #266 · where: Migration / compatibility
  - **Evidence:**
    - Rejection reasons carry `rule_version` "so journaled decisions made under the old rule stay distinguishable" (ADR 0004:50; `gate.py:67` `hard-filter.v3`; `rule_versions()` in `src/decisions/strategy.py:43-60`).
    - Commits 4-5 change gate decisions without a bump. `strategy_version` changes only incidentally, through the `phase2_prompt` bump in commit 6.
  - **Fix:** state whether `_RULE_VERSION` / `rule_version` moves to `hard-filter.v4` (update `tests/test_hard_filter_integration.py:129,645,658`), or why the strategy_version change from commit 6 is enough.
- **F10** · kind: completion · severity: low · issue: #266 · where: commit 4
  - **Evidence:** `should_run_llm` returns False when `principal_skill_mismatches` is non-empty (`extractor.py:821`) and is also triggered by UNKNOWN list-word skills (`:838`). With the gate off, LLM enrichment frequency changes for non-IT jobs when AI is on.
  - **Fix:** add one sentence in Regression risks.
- **F11** · kind: completion · severity: low · issue: #268 · where: "Not touched: … feedback_events"
  - **Evidence:** `feedback_events.decision_id` can point at a deleted decision (`src/feedback/storage.py:66`). Its consumer falls back to the job's latest decision (`src/evaluation/feedback_dataset.py:161-170`).
  - **Fix:** state this explicitly, or exclude candidates referenced by `feedback_events.decision_id` (safer: `AND NOT EXISTS (SELECT 1 FROM feedback_events f WHERE f.decision_id = d.decision_id)`, guarded by a table-exists check).
- **F12** · kind: completion · severity: low · issue: #325 · where: Proposed solution step 1
  - **Evidence:** the no-run, no-department branch passes `limit=limit, offset=offset` (`jobs.py:428-432`). `tests/test_ranking_correctness.py:702-761` calls `_get_jobs_filtered` directly.
  - **Fix:** "With `page=None` that branch passes `limit=None`. The new `columns` parameter is keyword-only with default `None` (`SELECT *`). Add `tests/test_ranking_correctness.py` to the regression list."
- **F13** · kind: completion · severity: low · issue: all · where: header and Part C
  - **Evidence:**
    - The plan file is committed inside `fix(frontend)` commit 1. CLAUDE.md §11.6 says never to combine a fix with docs.
    - The batch is pushed to `main` directly, against CLAUDE.md §11.1. That is the /issue-run workflow's design, but the plan does not cite the authorization.
  - **Fix:** make the plan file its own `docs(automation)` commit 0, and quote the owner or workflow authorization for the direct push.
- **F14** · kind: completion · severity: low · issue: #266 · where: commit 4 "Why a key…"
  - **Evidence:** the existing profile switch `matching.principal_skill_gate` (`src/models/profile.py:277`, `gate.py:267`) already turns off the title and AI rejection paths.
  - **Fix:** "Not reused: it is a user setting, it would also hide the OR-alternative and uncorroborated flags, and it does not cover the description path or tie to the line of work."
- **F15** · kind: completion · severity: low · issue: #266 · where: Migration / compatibility
  - **Evidence:** reasoning. A user-edited `config/presets/it.yaml`, or a custom IT preset copied from it before this change, lacks `technology_gate` → default False → IT checks silently off. The installer only copies when missing (`FindYourJob.iss:90`); only `v1.0.0` is tagged, and it had no presets.
  - **Fix:** document this in the preset header and in ADR 0029 ("a copied preset must add `requirements.technology_gate: true` to keep technology checks").

## Questions I answered myself
- **Is the decision journal in `jobs.db`?** Yes. `DecisionStorage` is built on `app.state.db_path` (`src/api/routes/decisions.py:86`; module docstring "tables live in jobs.db"). The plan should state it.
- **Do `job_decisions.source` and `content_hash` always exist?** Yes, in the `CREATE TABLE` (`src/decisions/storage.py:116`). The plan's step 2 check is only defensive.
- **Does `backup_database` with a label rotate the new copy away?** No; it rotates only `*-upgrade-*` (`migrations.py:170`). The plan already notes this quirk.
- **Do light `Job` rows validate?** Yes; every `Job` field has a default (`src/models/job.py:35-76`) and `JobDetailOut.countries` = `Job.countries` (`jobs.py:1325`).
- **Is `last_failure_reason` already on the breaker rows the Sources page receives?** Yes (`BreakerState.to_row`, `circuit_breaker.py:50-54`; TS `SourceBreaker`, `api/sources.ts:96-102`).
- **Does i18n use ICU?** Yes, with `escapeValue: false` (`frontend/src/i18n/index.ts:4,64`). React escapes the raw error text.
- **Can a monkeypatch of `_all_listed` reach the dashboard?** Yes; it is imported at call time (`dashboard.py:41`).
- **Do the G-MO-T goldens use `config/`?** Yes (`tests/test_g_mo_t_gate.py:45`), so presets are found there.

## Checklist
0. **Newcomer could follow without guessing?** No. F1 (contradictory algorithm and test), F2 (unsafe config dir for presets) and F3 (race) force guessing. Everything else is followable.
1. **Problem understood?** Yes for all six. Matches my restatement and the issue texts.
2. **Root cause supported by code?**
   - #324: `schemas.py:194-219` has no `reason_key`; `pipeline.py:253-254` whitelists.
   - #274: `circuit_breaker.py:102-106`, `source_selection.py:48-67,110-113`.
   - #268: inventory definition, `align_stored_ids`.
   - #266: `principal_skill.py:70-96,331-393`, `extractor.py:241-246,281-296,580-625`, `gate.py:593-617`.
   - #325: `jobs.py:531-544` paging loop around a full recomputation.
   - #283: only partly. It misses `runner.py:224-281` (F3).
3. **Fix addresses the root cause?** Yes, except #283 (F3) and the #266 commit 5 framework path (F1).
4. **Simpler or more robust?**
   - #266: presets for evaluation from `DEFAULT_CONFIG_DIR` (F2).
   - #283: adaptive `refetchInterval` (F3).
   - The others are already minimal.
5. **Regressions; callers checked:**
   - `SourceStats` consumers (`pipeline.py:128,309`, `schemas.py:253,474`).
   - `reason_key` readers (`run_outcome.py:48`).
   - `RequirementExtractor` constructions (orchestrator:866, runner:171, extractor_agreement:53).
   - Lab/evaluation `config_dir` users (F2).
   - `_get_jobs_filtered` / `_all_listed` callers (`jobs.py:394-432,525,566,659`; `dashboard.py:46`; `test_ranking_correctness.py`).
   - Runner event order (F3).
6. **Contracts:**
   - Additive optional API fields (#324, #274).
   - Additive preset key (#266).
   - Internal dataclass field (#266, F8).
   - No DB schema change; #268 is a data migration.
   - `job_understanding_v2` changes `rule_versions()`, so `strategy_version` changes (F9).
7. **Security:**
   - Raw site error text is rendered as a React text node (escaped).
   - The `_COUNT_COLUMNS` SQL list is constant (no injection).
   - Backup refused while an erasure is pending (`migrations.py:127-129`).
   - No network or secrets involved.
   - No lab data read.
8. **Edge cases:**
   - Empty/absent `job_decisions`: plan step 2.
   - Low disk: `backup_database` returns None → retried.
   - Old rows without keys: fallback to the recorded reason.
   - ICU count null: guarded.
   - Framework-only titles: F1.
   - Bundle config dirs: F2.
   - Event-before-slot-release race: F3.
   - Windows line endings: LF check is in Part C.
9. **Migrations and backward compatibility:**
   - #268 is marker-based, run once, backup first, atomic; the old journal schema is handled.
   - The preset key is default-off with the installer copy rule (F15).
10. **Tests sufficient? Fail without the fix?**
   - Mostly yes.
   - The #266 commit 5 test fails against the stated algorithm (F1).
   - The #283 vitest models the wrong event order (F3).
   - There is no test for the bundle `config_dir` case (F2).
   - I ran `tests/test_source_breaker.py`, `test_source_selection.py`, `test_job_list_api.py` and `test_g_mo_t_gate.py` at `65a0aed`: 68 passed.
11. **Stage boundaries:** respected. The technology switch is computed in the orchestrator and runner and passed to `src/requirements` as a bool. The migration lives in `src/storage`; the UI changes are presentation only.
12. **Scope:** within the issues, apart from the #283 extra fix, which the owner approved (Q4).
13. **Other open issues:** #289 is kept separate (orchestrator). #332 retention is independent. No overlap found among the batch except `SourceStats` (additive).
14. **Hiding the problem?** No silenced errors. The #268 `try/except` is fail-open with a warning. No test is weakened; the `test_phase2.py:681` pin change is an intended value change.

## What I tried that did not break it
- `_not_run_row` extras vs the key lookup: `reason_key(paused_reason)` returns None, so the extra `reason_key` survives (`source_selection.py:63-68`).
- The Settings fixture already has the `bundesagentur` breaker with `last_failure_reason:'timeout'` (`Settings.test.tsx:63-65`). The existing retry test's text is kept.
- The French strings contain no `DEVELOPER_TERMS` (`frenchWording.test.ts:7`).
- The #268 predicate cannot touch rejected decisions or cleanup history without a same-hash stored row. `idx_jobs_source_content_hash` exists (`sqlite.py:169`).
- The #325 count path is spied on the module global (`list_jobs` calls `_get_jobs_filtered` by name). The consumers need only id, countries and len.
- G-MO-T non-IT goldens have no skill reasons or flags, so commit 4 should not move them.
- No pinned test outside `tests/test_phase2.py:681` breaks from the version bump (`test_phase2_profile_injection.py:301-310` passes v1 explicitly).
- `presets.py` lazy-imports `domain_vocabulary`, which imports nothing from `src/discovery`, so there is no cycle.

## Coverage
- **Plan:** `docs/automation/plans/integration-2026-12-02.md`, all 938 lines.
- **Issues:** #324, #274, #268, #266, #325, #283, with their (empty) comment threads.
- **Backend files:**
  - `src/api/schemas.py:190-221`
  - `src/api/routes/pipeline.py:240-275`
  - `src/api/routes/sources.py:25-160`
  - `src/pipeline/source_selection.py:40-120`
  - `src/pipeline/circuit_breaker.py:44-110`
  - `src/decisions/storage.py:60-140`
  - `src/storage/migrations.py:1-200`
  - `src/storage/runs.py:125-160`
  - `src/api/app.py:100-200`
  - `src/requirements/extractor.py:200-310,560-640,740-850`
  - `src/requirements/principal_skill.py:60-480`
  - `src/requirements/gate.py:180-300,575-625`
  - `src/discovery/presets.py`
  - `src/pipeline/domain_vocabulary.py:140-175`
  - `src/pipeline/orchestrator.py:850-880,393-403,1170-1190`
  - `src/evaluation/runner.py:150-180`
  - `src/lab/bundle.py`, `src/lab/experiment.py:195-215`, `src/lab/__main__.py:112-126`
  - `src/decisions/strategy.py:40-90`
  - `src/api/routes/jobs.py:255-680,1232-1310`
  - `src/api/routes/dashboard.py:25-55`
  - `src/api/runner.py:60-110,142-148,180-285`
  - `src/models/job.py`
  - `src/upgrade/config_migration.py:1-110`
  - `src/ai/eligibility.py:44-90`
  - `src/evaluation/feedback_dataset.py:155-170`
- **Frontend files:**
  - `frontend/src/components/SourceStatus.tsx`
  - `frontend/src/components/settings/SourcesCard.tsx:40-130`
  - `frontend/src/pages/Dashboard.tsx:220-250,476-530`
  - `frontend/src/pages/Pipeline.tsx:70-95`
  - `frontend/src/api/types.ts`, `frontend/src/api/sources.ts`, `frontend/src/api/core.ts`
  - `frontend/src/hooks/usePipelineEvents.ts`
  - `frontend/src/i18n`
  - French locale (`sourceStatus`)
- **Tests and fixtures:**
  - `Settings.test.tsx`, `SourceStatus.test.tsx`
  - `tests/test_source_selection.py`, `tests/test_source_breaker.py:247-258`
  - `tests/conftest.py:195-235`, `tests/test_job_list_api.py:51-76`
  - `tests/test_g_mo_t_gate.py` and the golden JSONs
  - `tests/test_lab_promotion_authority.py:36-56`, `tests/test_lab_agent.py:24-37`
  - `tests/test_phase2_profile_injection.py:280-310`
  - pinned `hard-filter.v3` tests
  - `tests/replay/inventory.py`
- **Other:** `packaging/windows/FindYourJob.iss:88-91`; the prototype diffs in `scratchpad/proto` (principal_skill.py, jobs.py).
- **Run:** pytest on 4 files at `65a0aed`, 68 passed.

## Residual risks / not verified
- I did not run the planned prototypes or benchmarks myself. The #325 timings (0.17-0.33 s) and "389 passed" are the author's numbers.
- I did not measure how long the post-event work in `runner.py` takes on a real database (F3 holds whatever its length; it decides how long the lag is).
- No frontend tests were run (no `node_modules`).
- The commit 4 three-path switch was not prototyped (only commit 5 was). The golden safety rests on my reading that the goldens carry no skill reasons or flags.
- #268 on real audited copies (24 and 15 orphans) was not checked; only the plan's synthetic case.

## Dispositions — round 1

F1: accepted — fixed in #266 Proposed solution "Commit 5" (one `_TITLE_ROLE_WORDS` = `_ROLE_NOUNS_PATTERN` + `lead`, applied to both the `_CORE_LANGUAGES` loop and the `_FRAMEWORK_TO_LANGUAGE` loop; R and .NET not gated), #266 Tests (commit 5 test adds "Spring Boot / Angular" and "Développeur Spring Boot") and A.6 Q2 note; re-run of the 13 gate/evaluation files with this exact rule on the scratch copy: 478 passed, 2 skipped (command and outputs recorded in Commit 5).
F2: accepted — fixed in #266 Proposed solution "Commit 4" (helper reads presets from `<config_dir>/presets` if present, else `DEFAULT_CONFIG_DIR`; domain keywords still from `<config_dir>/filters.yaml`), #266 Tests (`test_a_bundle_strategy_keeps_it_technology_checks`) and Regression risks.
F3: accepted — fixed in #283 Evidence (runner order), Root cause (3), Proposed solution (commit 9 adaptive `refetchInterval` + immediate invalidate, `usePipelineEvents` called before the query, timing script for the commit body), Tests (vitest modelling event first, release later; fast-poll limited to the run-end window), Regression risks and Acceptance criteria.
F4: accepted — fixed in #266 Required changes and Acceptance criteria (issue AC → status table; commits 4-6 `Refs #266`; AC2 stays open on #266), A.5 orchestrator note, A.7 drafted follow-ups, Part C table.
F5: accepted — fixed in #324 Tests (allowed case sets `routes['GET /collection/status']` directly with `france_travail_web` allowed; Bundesagentur keeps "Collected").
F6: accepted — fixed in #274 Files/components affected (both local `SourceRow` interfaces get the three optional fields).
F7: accepted — fixed in #266 Tests (`tests/test_g_mo_t_gate.py::test_no_decision_moved_against_the_baseline`, line 52).
F8: accepted — fixed in #266 Proposed solution "Commit 4" AI path (`JobRequirements` also read by `src/ai/eligibility.py` and `src/ai/models.py`, education/experience only).
F9: accepted — fixed in #266 Proposed solution "Commit 4" (rule version `hard-filter.v3` → `hard-filter.v4` in `gate.py:67` and `models.py:248,297`; pins in `tests/test_hard_filter_integration.py:129,645,658` updated; commit 5 stays under v4 because commits 4-6 land in one push) and Part C commit 4.
F10: accepted — fixed in #266 Regression risks (`should_run_llm` call frequency for non-IT profiles with AI on).
F11: accepted — fixed in #268 Proposed solution (candidate query excludes decisions referenced by `feedback_events.decision_id`, guarded by a table-exists check; journal location stated) and Tests (`test_a_decision_with_feedback_is_kept`).
F12: accepted — fixed in #325 Proposed solution steps 1 and 3 (`page=None` → `limit=None, offset=0` in the no-run branch; keyword-only `columns=None`) and Tests (`tests/test_ranking_correctness.py` added to the regression list).
F13: accepted — fixed in the header (plan file is its own commit 0; CLAUDE.md §11.1 at `65a0aed`, changed by `89f7d40`, quoted: "Commit and push to `main` directly. Only create a branch or a pull request when the user explicitly asks for one.") and Part C commit 0.
F14: accepted — fixed in #266 Proposed solution "Commit 4" (why `matching.principal_skill_gate` is not reused).
F15: accepted — fixed in #266 Migration / compatibility (copied/edited presets without the key), Proposed solution commit 6 (`it.yaml` header comment and ADR 0029 text state the rule).
F4 (correction after the orchestrator's revised guidance): AC2 now follows the owner's literal answer — moving the IT word list to `config/presets/it.yaml` is deferred to a separate follow-up issue drafted in A.7 (the owner creates it), not kept open on #266; commits 4-6 keep `Refs #266`, and #266 is closed by the owner/orchestrator only after that issue exists; updated in A.5, A.7, #266 Required changes, Proposed solution (ADR text), Acceptance criteria table, Out of scope and Part C.


## Red Team verdict — round 2 (plan)

Approved plan content hash (before this verdict was appended): b470e1542108195da016c17fe9f1b13f1a8ff4f82bcda536028668d6fba981d2. Open low findings F16 and F17 are applied by the implementer in commits 4 and 9.

VERDICT: APPROVE
MODE: plan
ISSUE: #324, #274, #268, #266, #325, #283
- #324: APPROVE
- #274: APPROVE
- #268: APPROVE
- #266: APPROVE (one low finding open: F16)
- #325: APPROVE
- #283: APPROVE (one low finding open: F17)
ROUND: 2
PLAN_SHA256: b470e1542108195da016c17fe9f1b13f1a8ff4f82bcda536028668d6fba981d2 (matches the given hash)
REVIEWED_SHA: 65a0aede9c99651a09cabf91cd78b4f98fad8f50 (worktree HEAD; plan file untracked)

All 15 round-1 findings are resolved, and I checked each fix against the code. Two new low findings are left for the author (F16, F17). The plan's own copy of my round-1 verdict (lines 1100-1354) is a record, not evidence, so I did not use it to judge anything.

## What I understood
**The problems:**
- #324: while collection is frozen, Settings › Sources says "Collectée", and the run tables show the freeze reason in English.
- #274: a source paused by the circuit breaker shows English text, and Settings shows the pause twice.
- #268: old databases still hold accepted decisions and scores whose offer is stored under another id with the same source and content hash.
- #266: an IT word list rejects ordinary titles for non-IT profiles.
- #325: the dashboard and the count endpoints rebuild the whole job list once per page of 500.
- #283: the "Running…" button lags after a run ends.

**The plan, in order:**
- Commit 0: the plan file alone.
- Commit 1: add `reason_key` to `SourceStats`, and show "En pause" for a configured source that is not allowed.
- Commit 2: a breaker-pause key plus the last error, a French plural sentence, and the duplicate hidden.
- Commit 3: a backup, then a one-time delete of duplicate orphan decisions. Decisions that some feedback points to are kept.
- Commits 4-6 (#266):
  - The technology checks run only for IT-preset profiles, on the title, description and AI paths.
  - Presets fall back to the app's `config/` for strategy bundles.
  - The rule version moves to `hard-filter.v4`.
  - For IT titles, a language counts only when a role word is present, in both the language loop and the framework loop.
  - Mixed prompt examples, `job_understanding_v2`, and an ADR fix.
  - All three commits say `Refs #266`; follow-ups are drafted in A.7.
- Commit 7: build the listed set once, with light columns.
- Commits 8-9: read the run state after counting the list; refetch right away when the run ends, then every 0.5 s until the server releases the run; record the timing.

## Earlier findings
- **F1** (role-word rule left the framework loop open): resolved.
  - The plan (lines 661-683) now gates both loops with one `_TITLE_ROLE_WORDS`.
  - The proto diff confirms it: `has_role and …` on both the language loop (`principal_skill.py:352`) and the framework loop (`:383`). The constant is built exactly as `_ROLE_NOUNS_PATTERN.pattern.replace(r"dev\b", r"dev\b|lead")`.
  - I re-ran the 13 gate/evaluation files on `scratchpad/proto` (its `src` resolves inside proto): **478 passed, 2 skipped**.
- **F2** (evaluation/lab bundles have no presets): resolved.
  - Lines 609-624 add a fallback to `DEFAULT_CONFIG_DIR`.
  - The precedent is real: `src/pipeline/scoring.py:696` calls `load_presets()` with no argument.
  - A test covers it: `test_a_bundle_strategy_keeps_it_technology_checks`.
- **F3** (end event published before the runner frees the slot): resolved.
  - The plan documents the runner order and adds an adaptive `refetchInterval`, which React Query `^5.102.3` accepts as a function (`frontend/package.json:15`).
  - The new vitest models the real order (event first, release later).
  - The 409 claim is correct: `src/api/routes/pipeline.py:81-83`.
- **F4** (#266 closed with an unmet acceptance criterion): resolved. An acceptance-criteria table is at lines 819-827, every #266 commit says `Refs #266`, and the AC2 follow-up is drafted in A.7, row 5.
- **F5** (frozen-source test fixture): resolved (lines 274-281).
- **F6** (local `SourceRow` types): resolved (lines 360-363).
- **F7** (wrong golden test name): resolved (line 781).
- **F8** (other readers of `JobRequirements`): resolved in Commit 4 (lines 636-638). A stale sentence remains elsewhere; see F16.
- **F9** (rule version): resolved (lines 650-659).
  - I checked the side effects. Only the three pins in `tests/test_hard_filter_integration.py` assert v3; `Review.test.tsx:54` only uses it as fixture data.
  - Evaluation golden fingerprints do not include `rule_versions()`: `src/evaluation/runner.py:329-337` hashes only profile, filters and scoring. So the goldens' `strategy_fingerprint` does not move.
- **F10** (how often the LLM runs): resolved (lines 805-809).
- **F11** (feedback pointing at a deleted decision): resolved.
  - The plan adds a `NOT EXISTS feedback_events` guard (lines 462-470) and a new test.
  - `idx_feedback_decision` exists (`src/feedback/storage.py:77`), and the class name `FeedbackStorage` is right (`:34`).
- **F12** (no-run branch and `_get_jobs_filtered` signature): resolved (lines 882-894, 926).
- **F13** (direct push to `main`): resolved. `git show 65a0aed:CLAUDE.md` §11.1 says "Commit and push to `main` directly", introduced by `89f7d40`, which is an ancestor of `65a0aed`. My round-1 point came from an older copy of CLAUDE.md. Commit 0 now holds the plan alone.
- **F14** (why not the existing `principal_skill_gate`): resolved (lines 603-606).
- **F15** (copied presets lose the checks): resolved (lines 785-790, 701-709).

## Findings
- **F16** · kind: completion · severity: low · issue: #266 · where: "Files/components affected", line 719
  - **Evidence:** this sentence still says "`JobRequirements` fields used only in `src/requirements`", which contradicts the corrected text at lines 636-638 (also read by `src/ai/eligibility.py`).
  - **Fix:** replace it with: "`JobRequirements` is built in `src/requirements` and also read (education/experience only) by `src/ai/eligibility.py`."
- **F17** · kind: completion · severity: low · issue: #283 · where: "Timing to record", lines 1008-1015
  - **Evidence:** `PipelineRunner.start_run` raises `CollectionFrozen` unless `freeze.pipeline_allowed(...)` (`src/api/runner.py:101-102`). The freeze is on in the product (`tests/conftest.py`, the `_collection_freeze_off_unless_marked` fixture), so the scratch script as written would fail before it times anything.
  - **Fix:** add "with `src.collectors.freeze.pipeline_allowed` patched to return `True` (as the test suite does)". `run_pipeline` is imported at module level (`runner.py:22`), so patching `src.api.runner.run_pipeline` works as the plan says.

## Questions I answered myself
- **Does the rule-version bump move the G-MO-T or synthetic goldens?** No. The evaluation fingerprint hashes only profile, filters, scoring (and esco/llm) (`runner.py:329-337`). No fixture contains `hard-filter` except `config_v1/sources.yaml`, which is unrelated.
- **Does patching `src.api.runner.run_pipeline` reach the runner?** Yes; it is imported at module level (`runner.py:22`).
- **Do tmp config dirs in pipeline tests now pick up the repo presets?** Yes, through the fallback. Any test whose profile does not resolve to IT loses the technology checks. The plan's full `-m "not network"` run at commit 4 will show that, with the stop-and-report rule.

## Checklist
0. **Can a newcomer follow the plan?** Yes. No open questions; F16 and F17 are polish.
1. **Problem understood?** Yes, all six. Unchanged from round 1.
2. **Root cause supported by code?** Yes. #283 now includes the runner order at `runner.py:224-281`.
3. **Does the change fix the cause?** Yes. F1, F2 and F3 are fixed at the cause.
4. **Simpler option?** The adaptive poll is the smallest safe option. The plan explains why it does not trust the end event alone (the 409 during post-run work).
5. **Regressions; callers checked:** bundle and lab `config_dir` users; `rule_version` pins across `src`/`tests`/`frontend`; evaluation fingerprint inputs; `feedback_events` references; `_get_jobs_filtered` direct callers.
6. **Contracts:** additive API fields, an additive preset key, an internal dataclass field, and `rule_version` v4 (intended, ADR 0004). No DB schema change.
7. **Security:** no change from round 1. Raw error text is rendered escaped; the SQL column list is constant; the backup is refused while an erasure is pending.
8. **Edge cases:** bundles without presets, feedback-referenced decisions, framework-only titles, the event-before-release race, and the no-run branch are all covered now.
9. **Migrations / compatibility:** #268 runs once behind a marker, backs up first and is atomic. The preset key is default-off and documented.
10. **Tests:** they fail without the fixes as described, including the bundle test and the real-order vitest. I re-ran the proto: 478 passed, 2 skipped. Baseline at `65a0aed` (round 1): 68 passed on 4 files.
11. **Stage boundaries:** kept. The preset decision is passed into `src/requirements` as a boolean.
12. **Scope:** stays within the issues; follow-ups are only drafted (A.7).
13. **Other issues:** #289 kept separate; #332 independent; #266 stays open until the AC2 issue exists.
14. **Hiding the problem?** No. The pinned-test changes (`hard-filter.v4`, `job_understanding_v2`) are intended value changes; no test is skipped or weakened.

## What I tried that did not break it
- Re-ran the role-word prototype with the exact both-loop rule: 478 passed, 2 skipped.
- Looked for golden or fingerprint fallout from `hard-filter.v4`: none (`runner.py:329-337`; no fixture contains `hard-filter`).
- Checked that React Query v5 accepts a function for `refetchInterval` (`package.json:15`) and that the 409 path exists (`pipeline.py:81-83`).
- Checked the feedback guard's index and class (`src/feedback/storage.py:34,66,77`).
- Checked the `load_presets()` fallback precedent (`src/pipeline/scoring.py:696`).
- Checked that CLAUDE.md §11.1 at `65a0aed` allows direct pushes (`89f7d40` is an ancestor).

## Coverage
- **Plan sections:** header, A.1-A.7, all of Part B, Part C, Dispositions round 1 (lines 1355-1372).
- **Code:**
  - `src/requirements/principal_skill.py` (proto diff); `src/api/runner.py:12-23,101-102`; `src/api/routes/pipeline.py:78-88`
  - `src/pipeline/scoring.py:690-700`; `src/evaluation/runner.py:325-337`; `src/evaluation/store.py:30-62`
  - `src/feedback/storage.py:34,66,77`; `frontend/package.json:15`
- **Tests and fixtures:** `tests/fixtures/evaluation/golden/*`; every `hard-filter.v` reference in `src`, `tests` and `frontend`.
- **History:** `git show 65a0aed:CLAUDE.md` §11.1; `git log -- CLAUDE.md`.
- **Run:** pytest of the 13 gate/evaluation files on `scratchpad/proto`.

## Residual risks / not verified
- Commit 4's three-path switch and the bundle fallback were not prototyped. Their effect on tests that use tmp config dirs depends on the full-suite run at commit 4.
- I ran no frontend tests (no `node_modules`). The adaptive-poll vitest with fake timers is untried.
- The real post-run delay ("end event → slot released") is unmeasured until commit 9's timing script runs; the plan reports it instead of claiming the 2 s target if it exceeds 1.5 s.
- #325's numbers and #268 on the real audited copies are the author's evidence; I did not reproduce them.
