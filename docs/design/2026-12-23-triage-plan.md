# "Trier en 5 minutes" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make reviewing offers fast: clear cards, the offer beside the list, a Nouveautés view that empties, and a better order.

**Architecture:** Five pull requests, one after the other. The API gains optional card facts, a per-offer seen date and an age-aware list order; the React page becomes a list with an offer pane whose filters live in the URL; the score's two level factors become one.

**Tech Stack:** Python 3.12, FastAPI, SQLite, pytest; React 19, TypeScript, react-router 7, react-query, i18next, vitest.

**Spec:** [2026-12-23-triage-design.md](2026-12-23-triage-design.md)

## Corrections to the spec found while planning

1. **The nearest-place rule breaks with the new weights.** With location 0.35 and skills 0.25, an offer at the nearest place with no matching skill loses to a remote one with every skill (0.9300 against 0.9475). `gates.top_location_bonus` therefore goes from 0.08 to **0.10** (0.9500 against 0.9475). Simulated on the same 360 offers: 0 shown offers lost, 20 gained, 18 of the top 20 kept.
2. **`tests/test_location_priority_protection.py` cannot pass unmodified:** it pins the old weights, factor names and bonus. Those values are updated; every assertion about which offer ranks first stays as it is.
3. **"Stored before the page opened" is not enough for "Tout marquer comme vu".** Offers are stored several minutes before their search becomes visible, so some would be marked without ever being shown. The server also refuses (409) when the visible search finished after `stored_before`.

## Global Constraints

- No new dependency, job source or hard filter. No offer is newly rejected.
- What was seen never changes a score, a filter or the order.
- The set of offers listed is unchanged by PRs 1 to 4.
- French interface text only, in `frontend/src/locales/fr/translation.json`; `npm run i18n:check` fails on unused keys.
- Tests use temporary databases and made-up profiles, never `config/profile.local.yaml` or `data/`.
- Never modify `data/`, `.env*`, `config/*.local.yaml`, `config/profile.yaml`. LF line endings. No personal details in the repository.
- Conventional Commits, explicit `git add` paths, no AI attribution. `gh` always with `--repo ItackFPS/Find-Your-Job-With-AI-Public`.

**Closing each pull request** (referred to as "Close the PR"):

1. `python -m pytest -m "not network" -q` and, in `frontend/`, `npm run lint`, `npm run build`, `npm test`, `npm run i18n:check`: all pass.
2. Check the change in the running app on a throwaway copy: a worktree in the scratchpad, a SQLite backup of the real database opened read-only, schedules disabled in the copy, port 8123. Light and dark, 1280 × 860 and 900 × 600. Delete the copy.
3. Read `git diff origin/main...HEAD`, run a code review, push, open the PR from the template, wait for CI, squash-merge, delete the branch, update `main`.

## Review Focus

1. `a` pressed on an offer already marked "Candidature envoyée": its status must not go back to "À postuler" (Task 4).
2. A search finishes while the page is open, then "Tout marquer comme vu": nothing unseen is marked (Task 6).
3. A publication date slightly in the future: the card says "aujourd'hui", never "-1 j" (Task 2), and the order gives no bonus (Task 8).
4. "Aucune expérience significative exigée": not read as asking for experience (Task 9).
5. Holding `j` down: key repeats are ignored, so a long press does not mark dozens of offers as seen (Task 4).

## File map

| File | Responsibility | Task |
|---|---|---|
| `src/api/card_facts.py` (new) | Distance, place and remote facts of one offer | 1 |
| `src/pipeline/explain.py` | Distance sentence | 1 |
| `frontend/src/utils/jobFacts.ts` (new) | Turns an offer into its card labels | 2 |
| `frontend/src/pages/jobs/JobCard.tsx` (new) | The card | 2 |
| `frontend/src/pages/jobs/useJobsParams.ts`, `FiltersMenu.tsx` (new) | Filters in the URL, and their menu | 3 |
| `frontend/src/hooks/useMediaQuery.ts` (new) | Wide or narrow | 4 |
| `frontend/src/pages/jobs/useReviewKeys.ts` (new) | Keyboard | 4 |
| `src/storage/migrations.py`, `sqlite.py`, `data_classes.py`, `src/models/job.py` | `seen_at` | 5 |
| `src/api/routes/jobs.py`, `schemas.py` | `new_only`, `opened_at`, seen routes, order | 6, 8 |
| `src/pipeline/list_order.py` (new) | Age penalty | 8 |
| `src/pipeline/level_wording.py` (new), `scoring.py` | Level factor | 9 |

---

# PR 1: card facts (`feat/offer-card-facts`, started from `docs/triage-design`)

### Task 1: Distance facts in the API and the explanation

**Files:** Create `src/api/card_facts.py`, `tests/test_card_facts.py`. Modify `src/pipeline/location_distance.py`, `src/api/schemas.py` (`JobDetailOut`), `src/api/routes/jobs.py` (`list_jobs`, single-offer route), `src/pipeline/explain.py` (Location block), `docs/vision.md`. Test also `tests/test_explain.py`.

**Interfaces:**
- Consumes: `distance_config(profile)`, `assess(job, cfg)`.
- Produces: `location_distance.remote_label(a: LocationAssessment) -> Literal["remote", "hybrid"] | None`; `card_facts.card_facts(job: Job, cfg: dict | None) -> dict[str, Any]` with keys `distance_km: int | None`, `distance_approximate: bool`, `place_name: str | None`, `remote_kind: str | None`; the same four optional fields on `JobDetailOut`.

- [ ] **Step 1:** Add "Trier en 5 minutes" to the roadmap in `docs/vision.md`, between phases 1 and 2, linking the design. Commit: `docs(vision): review offers faster before the CV import`.
- [ ] **Step 2: Write the failing tests** in `tests/test_card_facts.py`, with a home at Lyon (45.76, 4.84, INSEE 69123) and a 50 km radius:

```python
def test_a_commune_gives_an_exact_distance():
    f = card_facts(job(location="Villeurbanne (69)"), CFG)
    assert 0 < f["distance_km"] < 15 and f["distance_approximate"] is False
    assert f["place_name"] == "Villeurbanne"

def test_a_departement_is_approximate():
    f = card_facts(job(location=None, department="38"), CFG)
    assert f["distance_km"] is not None and f["distance_approximate"] is True

def test_without_a_home_every_fact_is_empty():
    assert card_facts(job(location="Lyon"), None) == EMPTY

def test_an_error_gives_empty_facts(monkeypatch):      # assess raises
    assert card_facts(job(location="Lyon"), CFG) == EMPTY

@pytest.mark.parametrize("mode,remote,expected", [
    ("remote", True, "remote"), ("hybrid", False, "hybrid"), ("on_site", False, None)])
def test_remote_kind(mode, remote, expected): ...      # asserts f["remote_kind"] == expected

def test_the_list_and_the_offer_carry_the_same_facts(isolated_app): ...
    # GET /api/jobs and GET /api/jobs/{id}: the four fields are equal
```

In `tests/test_explain.py`: inside the radius, a positive reason equals "À 12 km de chez vous (estimation)" (compute the number from `assess`); a département gives "À environ N km de chez vous (estimation)"; beyond the radius the reason is a concern ending in ", au-delà de vos 50 km"; a fully remote offer or a profile without a home keeps "Situé en France : correspond à votre lieu préféré".

- [ ] **Step 3:** `python -m pytest tests/test_card_facts.py tests/test_explain.py -q`. Expected: FAIL, `src.api.card_facts` missing.
- [ ] **Step 4: Implement.** `remote_label`: hybrid kind gives "hybrid"; accepted, restricted or unknown-with-evidence remote gives "remote"; else `None`. Approximate means the place or the home is known at département precision, or the commune is a "likely" homonym. Load the profile once per request; compute facts for the returned page only; log errors without the offer's text.
- [ ] **Step 5:** Same command, expected PASS. Then `python -m pytest tests/test_job_list_api.py tests/test_jobs_tier_visibility.py -q`: PASS.
- [ ] **Step 6: Commit** `feat(api): give each listed offer its distance, place and remote mode`.

### Task 2: The compact card

**Files:** Create `frontend/src/utils/jobFacts.ts`, `frontend/src/utils/__tests__/jobFacts.test.ts`, `frontend/src/pages/jobs/JobCard.tsx`. Modify `Jobs.tsx`, `api/types.ts`, `test/apiFixtures.ts`, `translation.json`. Delete `utils/locationBadge.ts` and `utils/sourceBadge.ts` (only the old card used them).

**Interfaces:**
- Consumes: the four fields of Task 1, optional on `Job`.
- Produces: `jobFacts(job: Job, t: TFunction): string[]`, in the order distance or place, remote mode, salary, contract, age; `<JobCard job selected dimmed onOpen? />`.

- [ ] **Step 1: Write the failing tests** (`jobFacts.test.ts`, French labels):

```ts
expect(facts({ distance_km: 12 })).toContain('12 km')
expect(facts({ distance_km: 40, distance_approximate: true })).toContain('≈ 40 km')
expect(facts({ distance_km: null, place_name: 'Lyon' })).toContain('Lyon')
expect(facts({ distance_km: null, place_name: null, location: 'Lyon 3e' })).toContain('Lyon 3e')
expect(facts({ remote_kind: 'hybrid' })).toContain('Hybride')
expect(facts({ salary_min: 24000, salary_max: 28000 })).toContain('24–28 k€')
expect(facts({ salary_min: 25000, salary_max: null })).toContain('25 k€')
expect(facts({ salary_min: 2100, salary_max: 2400 }).join()).not.toContain('€')   // monthly
expect(facts({ salary_min: 30000, salary_currency: 'CHF' }).join()).not.toContain('k')
expect(facts({ employment_type: 'full-time' })).toContain('Temps plein')
expect(facts({ published_at: inTwoHours })).toContain("aujourd’hui")
```

- [ ] **Step 2:** `npm test -- jobFacts`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement.** Contract labels reuse `jobDetail.employmentTypes.*`. The card shows title, company and place, one facts line that wraps, the score number, and the existing "Expirée" / "Source désactivée" badges. The tier label, the source circle and the skill chips leave the card; the offer page still shows source and skills.
- [ ] **Step 4:** `npm test && npm run lint && npm run build && npm run i18n:check`: PASS.
- [ ] **Step 5: Commit** `feat(frontend): show distance, salary and contract on offer cards`. **Close the PR.**

---

# PR 2: two panes and keyboard (`feat/offers-two-panes`)

### Task 3: Filters in the URL, tabs and the Filtres menu

**Files:** Create `pages/jobs/useJobsParams.ts`, `pages/jobs/FiltersMenu.tsx`, `pages/__tests__/JobsFilters.test.tsx`. Modify `Jobs.tsx`, `JobsListStatus.test.tsx` (the tracked checkbox becomes a tab), `translation.json`.

**Interfaces:**
- Produces: `useJobsParams(): { params: JobsParams; set(patch: Partial<JobsParams>): void; clear(): void; activeFilters: number }` where `JobsParams = { view: 'all' | 'tracked'; q: string; tier: string; remote?: boolean; country: string; department: string; expired: boolean; offset: number }`. URL names are the same; default values are left out of the URL. Changing any filter resets `offset`. `view` and `q` do not count in `activeFilters`.

- [ ] **Step 1: Write the failing tests:** opening `/jobs?tier=strong&q=linux` calls `GET /jobs` with `min_tier: 'strong', q: 'linux'`; the button reads "Filtres (1)"; choosing "Suivies" sends `tracked_only: true`; "Effacer" returns to `/jobs`; an unknown `tier` or `view` in the URL falls back to its default.
- [ ] **Step 2:** `npm test -- JobsFilters`. Expected: FAIL.
- [ ] **Step 3: Implement.** Tabs "Toutes" and "Suivies" use `role="tablist"` and show their counts. The menu is a disclosure button with `aria-expanded`; Escape closes it and returns focus. URL changes use `replace`.
- [ ] **Step 4:** `npm test && npm run lint && npm run i18n:check`: PASS. **Commit** `feat(frontend): keep offer filters in the address and group them in a menu`.

### Task 4: The offer beside the list, and the keyboard

**Files:** Create `hooks/useMediaQuery.ts`, `pages/jobs/useReviewKeys.ts`, `pages/__tests__/JobsPanes.test.tsx`. Modify `App.tsx`, `Jobs.tsx`, `JobDetail.tsx`, `test/axe.test.tsx`, `translation.json`.

**Interfaces:**
- Consumes: `useJobsParams`, `JobCard`.
- Produces: `useMediaQuery(query: string): boolean` (`false` without `matchMedia`); `JobDetail({ id, backTo }: { id: string; backTo?: string })`; `useReviewKeys({ onMove(delta: 1 | -1), onOriginal(), onApply(), enabled })`.

- [ ] **Step 1: Write the failing tests** (`matchMedia` stubbed for `(min-width: 1100px)`):

```text
wide: /jobs/b shows the list and offer b; card b has aria-current="true"
wide: /jobs shows "Choisissez une offre" and requests no /jobs/:id
narrow: /jobs/b shows offer b without the list; "← Offres" returns to /jobs with ?tier=strong kept
j and ArrowDown open the next offer, k and ArrowUp the previous; both stop at the ends
j typed in the search field, in a select, with Ctrl held, or with event.repeat moves nothing
o opens the original link; without a link it does nothing
a on an offer without status sends PATCH "to_apply"; on one marked "applied" it sends nothing
```

Add `/jobs/<fixture id>` to `PAGES` in `axe.test.tsx`.

- [ ] **Step 2:** `npm test -- JobsPanes`. Expected: FAIL.
- [ ] **Step 3: Implement.** Nest `:id` under `/jobs` and render the pane inside `Jobs`, which reads the id with `useMatch('/jobs/:id')`, so the list stays mounted. List about 360 px wide; each pane scrolls alone. On a narrow window the list is hidden, and the window scroll position is restored on return. Keyboard moves use `replace`, so Back returns to the list. After a move, focus the selected card and scroll it into view. The offer header shows `place_name` and the distance instead of the raw source location, and an "À postuler" button when there is no status.
- [ ] **Step 4:** `npm test && npm run lint && npm run build && npm run i18n:check`: PASS.
- [ ] **Step 5:** In the running app at 1280 × 860, count at least six visible cards beside a readable offer; report the number in the PR.
- [ ] **Step 6: Commit** `feat(frontend): read an offer beside the list, with keyboard keys`. **Close the PR.**

---

# PR 3: seen offers and Nouveautés (`feat/new-offers-view`)

### Task 5: Store when an offer was seen

**Files:** Modify `src/storage/migrations.py`, `src/storage/sqlite.py`, `src/storage/data_classes.py`, `src/models/job.py`. Test: create `tests/test_seen_offers.py`; extend `tests/test_storage_migrations.py`, `tests/test_erase_activity.py`.

**Interfaces:**
- Produces: `Job.seen_at: datetime | None`; `Storage.mark_seen(job_id: str, now: datetime) -> bool` (`False` for an unknown id; keeps an existing date); `Storage.mark_all_seen(job_ids: list[str], now: datetime) -> int`; `sqlite.seen_text(dt: datetime) -> str`, UTC ISO text with milliseconds, the only format written to the column.

- [ ] **Step 1: Write the failing tests:**

```python
def test_a_new_search_keeps_the_seen_date(db): ...          # upsert_job and upsert_jobs_batch
def test_marking_twice_keeps_the_first_date(db): ...
def test_a_status_marks_the_offer_seen(db): ...              # "to_apply" sets it; clearing the status keeps it
def test_erase_makes_every_offer_new_again(db): ...          # erase_activity() return value is unchanged
def test_first_start_marks_only_offers_older_than_7_days(old_db): ...
    # first_seen_at 8 days ago: seen; 6 days ago: new; NULL first_seen_at uses discovered_at
def test_the_first_start_rule_runs_once(old_db): ...         # an 8-day-old offer added later stays new
```

- [ ] **Step 2:** `python -m pytest tests/test_seen_offers.py -q`. Expected: FAIL, no `mark_seen`.
- [ ] **Step 3: Implement.** Add `"seen_at": "TEXT"` to `JOBS_COLUMNS`, `"seen_at"` to `PERSONAL_COLUMNS["jobs"]`, and append the last data migration:

```python
DataMigration(
    "mark_old_offers_seen",
    ("UPDATE jobs SET seen_at = strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now') WHERE seen_at IS NULL "
     "AND julianday(COALESCE(first_seen_at, discovered_at)) < julianday('now', '-7 days')",),
),
```

- [ ] **Step 4:** `python -m pytest tests/test_seen_offers.py tests/test_storage_migrations.py tests/test_erase_activity.py tests/test_data_classification.py tests/test_job_list_persistence.py -q`: PASS.
- [ ] **Step 5: Commit** `feat(storage): remember when an offer was opened`.

### Task 6: New offers in the API

**Files:** Modify `src/api/routes/jobs.py`, `src/api/schemas.py`. Test: `tests/test_seen_offers.py`.

**Interfaces:**
- Consumes: Task 5.
- Produces: `new_only: bool = False` and `opened_at: AwareDatetime | None = None` on `GET /api/jobs`, `/count`, `/countries`; `JobDetailOut.is_new: bool`; `PUT /api/jobs/{id}/seen` returning 204 or 404; `POST /api/jobs/seen` with `{"stored_before": AwareDatetime, "min_tier": <one of the five tiers>}` returning `{"marked": int}`, or 409 when the visible run's `completed_at` is after `stored_before`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_new_only_lists_unseen_offers_and_count_agrees(api): ...    # also with q, country, and no run
def test_opened_at_keeps_offers_seen_since(api): ...
def test_pages_skip_and_repeat_nothing_while_marking(api): ...      # 120 offers, pages of 50, mark page 1 between requests
def test_mark_all_leaves_lower_tiers_new(api): ...
def test_mark_all_leaves_offers_stored_later_new(api): ...
def test_mark_all_is_refused_when_a_search_finished_since(api): ... # 409, nothing marked
def test_seeing_offers_changes_no_score_and_no_order(api): ...      # ids and final_score equal before and after
def test_bad_input_is_refused(api): ...                             # date without zone and unknown tier: 422
```

- [ ] **Step 2:** `python -m pytest tests/test_seen_offers.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** In `_get_jobs_filtered` add the condition `(seen_at IS NULL OR seen_at >= ?)`; filter the text-search branch in Python with the same rule. Add `seen_at` and `first_seen_at` to `_COUNT_COLUMNS`. `POST /seen` takes its ids from `_listed_jobs(..., new_only=True)`, so it cannot mark an offer the view does not list.
- [ ] **Step 4:** `python -m pytest tests/test_seen_offers.py tests/test_job_list_api.py tests/test_jobs_tier_visibility.py -q`: PASS. **Commit** `feat(api): list new offers and mark them as seen`.

### Task 7: The Nouveautés view and the dashboard line

**Files:** Modify `api/core.ts`, `api/types.ts`, `Jobs.tsx`, `useJobsParams.ts` (`view` gains `'new'`), `JobCard.tsx`, `JobDetail.tsx`, `TodayCard.tsx`, `apiFixtures.ts`, `translation.json`. Create `pages/__tests__/JobsNew.test.tsx`, `docs/adr/0039-seen-offers.md`. Update `docs/adr/README.md`, `docs/architecture.md`.

**Interfaces:**
- Consumes: Task 6.
- Produces: `markSeen(id)`, `markAllSeen(storedBefore: string, minTier: string)` in `core.ts`.

- [ ] **Step 1: Write the failing tests:**

```text
/jobs opens "Nouveautés" when its count is above 0, else "Toutes"; an explicit ?view= always wins
opening an offer sends PUT /jobs/:id/seen once it has loaded, dims its card, keeps its place, lowers the tab count
an offer that fails to load is not marked
the emptied view says "Vous avez tout vu", links to "Toutes", and does not switch tab by itself
"Tout marquer comme vu" shows the number, and is absent with a search or an active filter
confirming sends the time the page opened, then empties the view
a 409 marks nothing, reloads the list and says that new offers have arrived
the dashboard says "12 nouvelles offres" and links to /jobs?view=new
```

- [ ] **Step 2:** `npm test -- JobsNew`. Expected: FAIL.
- [ ] **Step 3: Implement.** Take the opening time once, when `Jobs` mounts; send it as `opened_at` for the list only, never for the tab count. Renew it after "Tout marquer" and after a 409. After `markSeen`, update the cached list in place and refetch only the counts.
- [ ] **Step 4:** `npm test && npm run lint && npm run build && npm run i18n:check`: PASS.
- [ ] **Step 5:** Write ADR 0039 (per offer, display only, personal data, erased with the activity; compatible with ADR 0034). **Commit** `feat(frontend): add the Nouveautés view`. **Close the PR**, checking the first start on the database copy: the migration makes its backup and only offers of the last 7 days are new.

---

# PR 4: recent offers first (`feat/list-order-freshness`)

### Task 8: Age penalty in the list order

**Files:** Create `src/pipeline/list_order.py`, `tests/test_list_order.py`, `docs/adr/0040-list-order-by-age.md`. Modify `src/api/routes/jobs.py`, `config/scoring.yaml`, `docs/architecture.md`, `docs/adr/README.md`.

**Interfaces:**
- Consumes: `filter.freshness_reference(job)`.
- Produces: `ListOrderConfig(free_days: int = 3, full_days: int = 30, max_penalty: float = 0.10)`; `load_list_order_config(config_dir: Path) -> ListOrderConfig`, reading the top-level `list_order:` section; `age_penalty(age_days: float | None, cfg) -> float`; `order_jobs(jobs: list[Job], scores: dict[str, float], today: date, cfg) -> list[Job]`.

- [ ] **Step 1: Write the failing tests:**

```python
@pytest.mark.parametrize("age,expected", [
    (None, 0), (-1, 0), (0, 0), (3, 0), (16.5, 0.05), (30, 0.10), (90, 0.10)])
def test_age_penalty(age, expected):
    assert age_penalty(age, ListOrderConfig()) == pytest.approx(expected)

def test_a_recent_offer_passes_an_older_slightly_better_one(): ...  # 0.85 at 1 day before 0.91 at 28 days
def test_equal_offers_keep_their_order(): ...
def test_an_undated_offer_uses_its_first_sighting(): ...
def test_a_date_without_zone_is_read_as_utc(): ...
def test_missing_or_wrong_settings_use_the_defaults(tmp_path): ...  # no section, text values, full_days <= free_days
def test_the_list_changes_order_only(isolated_app): ...             # same ids, final_score and tier; count unchanged
def test_text_search_and_tracked_offers_keep_their_order(isolated_app): ...
def test_pages_follow_one_order(isolated_app): ...                  # pages of 2 joined equal the full list
```

- [ ] **Step 2:** `python -m pytest tests/test_list_order.py -q`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement.** Age is counted in whole UTC calendar days, so the order cannot move between two pages on the same day. Apply it in `_listed_jobs`, in the branch with a completed run, after the filters and before paging, not for `q` or `tracked_only`. Add `published_at` to `_COUNT_COLUMNS`. Add the three settings to `config/scoring.yaml` with one comment line each.
- [ ] **Step 4:** `python -m pytest tests/test_list_order.py tests/test_job_list_api.py tests/test_jobs_tier_visibility.py tests/test_upgrade_config_migration.py -q`: PASS.
- [ ] **Step 5:** Write ADR 0040 (order only, so ADR 0002 holds; age as in ADR 0012). On the database copy, report how many of the top 20 are 7 days old or less and more than 14 days old, before and after. **Commit** `feat(api): list recent offers before equally good old ones`. **Close the PR.**

---

# PR 5: the level factor (`feat/level-factor`)

### Task 9: One level factor

**Files:** Create `src/pipeline/level_wording.py`, `tests/test_level_fit.py`. Modify `src/pipeline/scoring.py`, `config/scoring.yaml`, `tests/fixtures/scoring_config/assembled_scoring_config.json`, and the tests that name the two old factors.

**Interfaces:**
- Produces: `wording_level(title: str | None, description: str | None) -> Literal["entry", "experienced"] | None`; `_score_level_fit(job, config, gate_result) -> float`; factor key `level_fit` in place of `seniority_match` and `experience_fit`; `build_scoring_config` adds `scoring.level_fit.use_wording: bool`.

- [ ] **Step 1: Write the failing tests:**

```python
@pytest.mark.parametrize("text,expected", [
    ("Débutant accepté", "entry"), ("Jeune diplômé bienvenu", "entry"), ("Première expérience", "entry"),
    ("Aucune expérience exigée", "entry"),
    ("Expérience significative", "experienced"), ("Solide expérience", "experienced"),
    ("Profil confirmé", "experienced"),
    ("Débutant non accepté", None), ("Débutants s'abstenir", None), ("Pas de débutant", None),
    ("Junior-entreprise", None), ("Aucune expérience significative exigée", None),
    ("Débutant accepté, expérience significative appréciée", None), ("", None)])
def test_wording(text, expected):
    assert wording_level("Technicien", text) == expected

def test_known_years_win_over_wording(): ...        # 3 years and "débutant accepté": 0.70
def test_wording_scores(): ...                      # entry 0.9, experienced 0.3, none 0.5
def test_a_title_at_a_target_level_scores_1(): ...  # "Technicien junior", no years: 1.0, as today
def test_a_title_above_the_targets_scores_0(): ...  # even with 1 year stated; the 0.55 multiplier applies
def test_wording_is_ignored_for_a_senior_target(): ...            # 0.5; also with no target level
def test_an_edited_older_configuration_keeps_its_level_share(): ...
    # seniority 0.15 + experience 0.10 and no level_fit section: level weight 0.25
def test_wording_never_rejects(): ...               # gate_jobs passes the same offers with and without it
```

- [ ] **Step 2:** `python -m pytest tests/test_level_fit.py -q`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement the wording** on lower-case text without accents (`’` read as `'`). First remove what cancels a phrase, then search:

```python
_CANCELLED = re.compile(
    r"(?:pas de |non[- ])debutante?s?|(?:debutante?s?|jeunes? diplomee?s?) (?:non acceptee?s?|refusee?s?|s'abstenir)"
    r"|junior[- ]entreprise|(?:sans|aucune|pas d')\s?experience (?:significative|confirmee|solide|averee)")
_ENTRY = re.compile(
    r"\bdebutant|\bjeunes? diplome|\bjunior\b|\bpremiere experience|\bsortie d'ecole|\b(?:sans|aucune) experience")
_EXPERIENCED = re.compile(
    r"\bexperience (?:professionnelle )?(?:\w+ )?(?:significative|confirmee|solide|averee|reussie)"
    r"|\bsolides? experiences?|\b(?:profil|professionnel) (?:confirme|experimente|senior)"
    r"|\bexpertise (?:confirmee|solide|averee)")
```

- [ ] **Step 4: Implement the factor**, in this order: title above the targets 0.0; known years, today's curve; title at a target level, today's value; wording if `use_wording`; else 0.5. Keep `_score_seniority_match` and `_score_experience_fit` as its inputs, so their own tests stay unmodified. `_seniority_gate_fired` reads `level_fit == 0.0`. `use_wording` is true when the highest target level, without the stretch level, is junior or below; no target means false. `level_fit` settings missing from an edited file fall back to its `experience_fit` curve and to the sum of its two old weights.
- [ ] **Step 5: Settings:** location 0.35, domain 0.25, skills 0.25, level 0.15, `entry_score: 0.9`, `experienced_score: 0.3`, `gates.top_location_bonus: 0.10`, in `scoring.yaml` and as code defaults. Rewrite the comments that explain the old weights and bonus.
- [ ] **Step 6: Update the tests that name the old factors.** Change names, weights and computed numbers only. No assertion about which offer ranks first, or about a gate, may be removed, reversed or loosened; if one fails, stop and tell the owner.
- [ ] **Step 7:** `python -m pytest -m "not network" -q`: PASS. **Commit** `feat(scoring): read the level from the words offers use`.

### Task 10: Thresholds, labels and the owner's comparison

**Files:** Modify `src/pipeline/scoring.py` (`_TIER_THRESHOLDS`), `frontend/src/utils/scoreToTier.ts` and its test, `tests/test_score_to_tier.py`, `JobDetail.tsx` (`KNOWN_FACTORS`), `translation.json`, `docs/architecture.md`, `docs/reference.md`, `docs/adr/0003-*.md`, `docs/adr/0005-*.md`, `docs/adr/README.md`. Create `docs/adr/0041-level-factor.md`.

- [ ] **Step 1:** In the scratchpad, not the repository, write a script that opens the real database read-only and scores the latest visible run's offers with `main` and with this branch, through the real gate and scoring functions. For each offer: `new final = stored final + 0.94 × (new deterministic − old deterministic)`. First check that `main` reproduces the stored deterministic scores; if it does not, find out why before using any number.
- [ ] **Step 2:** Choose whole-number thresholds above 60 so the shares of "Exceptionnelle", "Excellente" and "Solide" are as close as possible to today's (62, 97 and 56 of 360). 60 does not move. List every offer that would fall below 60.
- [ ] **Step 3:** Update both threshold tables and their tests. Add the factor label `level_fit` ("Niveau"); keep the two old labels for stored runs, with a test that shows a stored run's old factors.
- [ ] **Step 4:** `python -m pytest -m "not network" -q`, `npm test`, `npm run lint`, `npm run build`, `npm run i18n:check`: PASS. Write ADR 0041, amend 0003 and 0005. **Commit** `feat(scoring): keep tier shares stable with the level factor`.
- [ ] **Step 5: Owner's decision, blocking.** Show the owner the top 30 before and after, plus the offers falling below 60, in the conversation only (never on GitHub). Merge only on their yes: **Close the PR**. On a no, close it without merging and delete the branch.
