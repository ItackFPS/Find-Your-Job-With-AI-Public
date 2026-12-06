# Plan — issue #344: minimal Paramètres, every source on, manual searches only, simpler privacy actions

Size: **Big**. Every §11.4 trigger applies:

- API routes are removed: `/api/collection/*`, `/api/sources/overview`, `/api/sources/{name}/choice`,
  `/api/settings/background`, `/api/settings/autostart`, `/api/privacy/learning*`,
  `/api/privacy/recorded`, `/api/privacy/delete-all*`.
- Response shapes change: `/api/scheduler/status` and `/api/session`.
- The erase request body changes.
- The meaning of `data/settings.json` changes, and so does the onboarding step range.
- It touches several pipeline stages (collection gate, preflight, scheduling) and more than 6 `src/`
  packages: `collectors`, `pipeline`, `scheduler`, `api`, `privacy`, `launcher`, `embeddings`, plus
  `app_settings` / `source_enablement`, `frontend/`, `config/` and `docs/`.

Estimated changed non-test lines (mostly deletions):

| Area | Lines | Main content |
|---|---|---|
| frontend | ~1,300 | about 1,050 deleted (10 components, hooks, i18n keys, API helpers) and ~250 new or edited (EraseCard, Settings, Onboarding, Dashboard, TodayCard) |
| backend | ~1,900 | `freeze.py` 188, `delete_all.py` 288, scheduler automatic dispatch ~350, privacy routes ~180, `recorded.py` 89, app_settings ~140, routes ~250, launcher ~80, app.py ~120, other call sites ~150 |
| config/docs | ~300 | `schedules.yaml`, `sources.yaml` comments, ADR 0037, ADR 0015/0032/0036 notes, README, architecture/reference/windows-app/windows-installer |

The total is far past the ~400 lines / ~10 files of §11.10, so the work is split into **three pushes**
(see "Commit split and pushes").

## Shared part

- Issue covered: **#344** only.
- Worktree: `D:/Documents/Perso/Moi/Projets/Programmation/Claude/FYJ-workspace/public-repo-worktrees/fyj-344`,
  detached at `origin/main` 513c036.
- Python: `D:/fyjc/Scripts/python.exe`, always run from the worktree (`python -m pytest`). The venv has an
  editable install of another checkout, so scripts run with `-c "exec(open(...).read())"` from the worktree
  directory.

### Owner decisions, quoted

- 2026-12-04: "Paramètres: remove Sources (all collectors on; drop LinkedIn if disabled/gone), remove the
  Modèle local de rapprochement *setting only*, remove Apprentissage, remove 'Supprimer toutes les données';
  KEEP 'Effacer mon activité' but redo its UI."
- 2026-12-04, E4: "Effacer mon activité: KEEP, redo its interface (short list of what is erased / kept, one
  confirmation, no calibration option, never delete backups silently)."
- 2026-12-04, E1: "remove the collection-freeze notice and the four 'Réactiver' clicks after an update".
- 2026-12-05: KEEP the France Travail API collector (its credentials work).
- The app is French-only (#341), and the Profil cleanup (#343) has landed.
- 2026-12-05/06 (chat), answers to the investigation questions:
  - **Q1 freeze: "Delete it completely"**. Remove:
    - `freeze.py` and `/api/collection/*`;
    - every freeze check: runner, preflight, source_selection, scheduler, HelloWork routes, app start;
    - the `validation.py` link to the freeze test ids;
    - the freeze UI everywhere: notice, hook, Dashboard frozen states, scannerControl, Onboarding.

    ADR 0032 is superseded.
  - **Q2 unofficial sources: "Always on (Recommended)"**. Stored choices are ignored and the opt-in concept
    is removed. The expert opt-out is `config/sources.yaml`, documented in the README.
  - **Q3 terms notice: "README only"**.
  - **Q4 Apprentissage: "Pause/reset module only (Recommended)"**. The owner first wrote "delete the whole
    module of apprentissage and in the ui", then chose this option. Delete:
    - the pause/reset code in `src/privacy/learning.py` and its API;
    - the UI: LearningCard and the RecordedActivity view;
    - the `learning_paused` semantics.

    Personalization from feedback always runs (the stage is kept).

    `learning_reset_at`: the Red Team (F2) found that "delete the semantics" and keeping the stored reset date
    as a filter contradicted each other, so the owner was asked. **Owner answer 2026-12-06: "Keep honouring
    it (Recommended)"**. A reset date already stored stays a read-only filter, with no UI and no way to set a
    new one (C1).
  - **Q5 erase options: "Tracker checkbox only (Recommended)"**.
    - Keep "Conserver mon suivi de candidatures", default on.
    - Calibration answers are always kept and not mentioned.
    - The lab checkbox goes from the UI; the backend parameter may stay.
  - **Q6 backups: "Delete, but say it (Recommended)"**. Pre-erasure backups are still deleted, and both the
    erased list and the confirmation name them.
  - **Q7 delete all: "Remove all code now"**: module, routes, middleware, startup resume, launcher restart
    code, tests, docs. A delete-all still pending at upgrade must be handled safely.
  - **Q8 wizard: "Yes, here (Recommended)"**. Drop the Sources and Modèle steps, and remap or clamp the
    stored step index.
  - **Q9 other cards: "Remove them"**. The answer was refined three times:
    - daily time: "delete everything";
    - defaults: **"Manual searches only"**. Paramètres keeps only Données and Effacer mon activité. There is
      no automatic daily search: a search starts only when the user clicks run;
    - Windows start-up: **"Remove start-up entry (Recommended)"**. The app no longer starts with Windows,
      and an existing start-up entry is removed at the next launch;
    - scope: "Inside #344 (Recommended)".
  - **Q10 model: "Auto-download at start (Recommended)"**. The backend starts the background download when
    the model is missing. There is no UI.
  - **Q11 breaker reset: "Drop the button (Recommended)"**. The route is kept.

  - **Q12 HelloWork under manual-only (2026-12-06): "Search + background scan (Recommended)"**.
    "Lancer la recherche" starts the search at once with the other sources, and also starts an idle
    HelloWork scan in the background. When the scan finishes, the existing hook starts a follow-up search
    that adds HelloWork's offers. This is option (a) below.
  - **Q12 refined (2026-12-06, after Red Team F1): "Scan after search (Recommended)"**. With one click, the
    user's search runs. When it ends, whatever its outcome, the HelloWork scan starts. When the scan ends,
    the existing after-scan hook starts the follow-up search.

    Why the choice was refined: running the scan at the same time as the search makes them compete for
    `jobs.db`:
    - a locked `insert_job` skips an offer (`src/hellowork/scanner.py:336-345`, `continue`);
    - a locked `create_scan_run` fails the whole scan (`src/hellowork/scanner.py:260-270`);
    - `src/scheduler/service.py:726-733` documents sustained "database is locked" in exactly this overlap.

    **This refined choice supersedes option (a). B4 implements the refined choice.**
  - **F4 abandoned delete-all (2026-12-06): "Log + document (Recommended)"**. A leftover pending procedure is
    abandoned with a log line. C3 and ADR 0037 document it, and the uninstaller can still delete all data.
  - **Push split (2026-12-06): "Three pushes A→B→C (Recommended)"**. Each part is reviewed and pushed on its
    own, and #344 closes with the last commit of C.

There is no open owner question left.

### Correction recorded: how HelloWork is collected (background to Q12)

The coordinator first told the owner that the HelloWork daily scan "then runs inside your manual search".
**That is not what the code does.** Planning found the gap, and the owner was asked again (Q12, answered
above). Here is what the code does today:

- `config/sources.yaml:102-119` keeps HelloWork `active: false`, "DECOUPLED FROM THE MAIN PIPELINE RUN".
  The pipeline only *snapshots* offers that a separate ~30-minute scan already staged:
  `src/api/staged_sources.py:82-110`, `src/pipeline/orchestrator.py:624-641`
  (`prefetched_hellowork_jobs`).
- The scan itself starts only from `hellowork_daily` (`config/schedules.yaml:51-60`) or from the dashboard
  HelloWork card's "Scanner maintenant" (`POST /api/hellowork/scan`).
- When a scan completes, the scheduler already starts a pipeline run on its own
  (`src/scheduler/service.py:726-760`, `_start_pipeline_after_scan`).

With manual-only and no extra change, HelloWork offers would arrive only when the user presses the separate
HelloWork button. #345 F1 plans to remove that card ("one 'Lancer la recherche' button").

| Option | What "Lancer la recherche" does | Trade-off |
|---|---|---|
| **(a)** | Starts the pipeline now **and** a HelloWork scan in the background (if one is not running or rate-limited). When the scan completes, the existing after-scan hook starts a second search on its own, which adds the HelloWork offers about 30 minutes later. | One click collects every source. The follow-up run is automatic, but it is a direct consequence of the click. |
| (b) | Same background scan, but the after-scan auto-run is removed. HelloWork offers wait for the user's next click. | No run the user did not start. HelloWork results are always one search behind. |
| (c) | Scans HelloWork first, then runs the pipeline. | Every search takes about 35 minutes. |
| (d) | Nothing changes: HelloWork is collected only through its own dashboard button. | Smallest change. It conflicts with #345 F1, and HelloWork is effectively off once that card goes. |

**The owner first chose (a), then refined it to "Scan after search"** (Q12, 2026-12-06; see the quotes
above). That is option (c) without a waiting user: the user's search is not delayed, and the scan follows it.

### Implementation order and pushes

- **Push A, "every source on"** (commits A1–A5): removes the user-visible blocker (paused collection,
  reactivation clicks, opt-in switches). It can land alone.
- **Push B, "manual searches only"** (commits B1–B5): scheduler automatic dispatch, background settings,
  Start with Windows, the remaining wizard step, the HelloWork scan with the manual search (Q12 = (a)).
- **Push C, "privacy actions"** (commits C1–C4): Apprentissage, Effacer mon activité, Supprimer toutes les
  données.

Each commit is green on its own: targeted tests, plus frontend `npm run lint`, `npx tsc -b`, `npm test`
and `npm run i18n:check` when `frontend/` changes. Each push ends with `python scripts/compare_failures.py --run`.

### Files touched by more than one commit or push

| File | Pushes | Why |
|---|---|---|
| `src/api/app.py` | A (freeze, observed choices, model auto-download), B (scheduler wiring, background), C (delete-all startup, middleware, `/api/session`) | Separate hunks. |
| `frontend/src/pages/Settings.tsx` | A, B, C | Each removes its cards. |
| `frontend/src/pages/Onboarding.tsx`, `src/app_settings.py` (`ONBOARDING_MAX_STEP`) | A4 (sources + model, max 5→3), B3 (background, max 3→2) | Same clamp rule both times. |
| `frontend/src/locales/fr/translation.json` | every frontend commit | `i18n:check` fails on dead keys. |
| `frontend/src/components/settings/index.ts`, `queryKeys.ts` | A, B, C | Exports go as the cards go. |
| `frontend/src/api/sources.ts`, `api/journal.ts` | A, B, C | Helpers removed with their callers. |
| `src/scheduler/service.py` | A1 (freeze hook), A2 (`opted_in`), B1 (automatic dispatch) | |
| `tests/conftest.py`, `pyproject.toml` | A1 (freeze fixture and marker), A4 (no auto-download in tests) | |
| `README.md`, `docs/architecture.md` | A5, B5, C4 | |
| `docs/adr/0037-*.md` | created in A5, extended in B5 and C4 | |

### Interactions with other issues

- **#345 F1 (Dashboard):** #344 removes only the frozen states, the HelloWork card's `frozen` prop and the
  Today card's "Prochaine recherche" line. If #345 lands first, those hunks disappear. If #344 lands first,
  #345 removes less. B4 chains the HelloWork scan inside the scheduler, after the run that the existing
  run button starts, so it is independent of the card #345 removes.
- **#345 F3 (Labo removed):** consistent with dropping the erase lab checkbox here.
- **#345 F6 (wizard):** after #344 the wizard is `welcome → profile → done`. #345 F6 keeps only the
  `/welcome` redirect trap. The Language step is already gone.
- **#265** (whether a preflight-skipped source carries its stored offers): unaffected. The freeze skip reason
  disappears, and the other skip reasons stay.

### What stays (explicitly)

- The manual run: `POST /api/pipeline/run`, dashboard "Lancer la recherche".
- The HelloWork card's Scan / Pause / Resume (manual), its checkpoints and its 429 cooldown marker.
- The per-source circuit breaker (`src/pipeline/circuit_breaker.py`): it resumes on its own, at most 7 days,
  and the route `POST /api/sources/{name}/breaker/reset` and `GET /api/sources/breakers` stay.
- The preflight: France Travail credentials/auth skips and `DEGRADED`.
- The scheduler **as a manual dispatcher**: execution history, the tray's Pause/Resume scans,
  `pause_all`/`resume_all` used by erase and data cleanup, `adopt_pipeline_run`, the after-scan hook.
- The tray app and its notifications.
- The embedding API (`/api/embedding-model`).
- `data/backups` rotation, the data cleanup card, `GET /api/settings/notifications` (tray).
- `settings.sources.names.*` i18n keys: `JobDetail.tsx:435` uses them.

---

## A1 — Remove the collection freeze (backend)

### Problem statement
Every fresh or upgraded install starts with collection paused. The user must click "Réactiver" on four sources
before anything is collected.

### Evidence (commands + output)
This script was run from the worktree with `python -X utf8 -c "<script>"`. The new test
`test_fresh_settings_file_collects_every_configured_source` (below) asserts the same thing.
```python
import tempfile, pathlib
from src.collectors import freeze
from src.source_enablement import source_enabled
d = pathlib.Path(tempfile.mkdtemp()); s = d / "settings.json"
freeze.record_freeze(s)
st = freeze.status(s, "config")
print("fresh frozen:", st["frozen"], [(c["type"], c["allowed"]) for c in st["collectors"]])
for t in ("france_travail", "france_travail_web", "indeed", "hellowork"):
    freeze.reactivate(s, t)
print("after 4 reactivations frozen:", freeze.status(s, "config")["frozen"])
print("enabled after:", {n: source_enabled(n, "config", s) for n in ("indeed", "hellowork")})
```
Output:
```
fresh frozen: True [('france_travail', False), ('france_travail_web', False), ('hellowork', False), ('indeed', False)]
after 4 reactivations frozen: False
enabled after: {'indeed': False, 'hellowork': False}
```
Baseline: 177 passed across the 8 targeted test files listed under "Tests".

### Root cause
`src/collectors/freeze.py:95-99` requires validated **and** user-reactivated. A missing state reads as frozen
(`:17-18`). `record_freeze` runs at every start (`src/api/app.py:255-263`), and only
`POST /api/collection/{type}/reactivate` clears the freeze (`src/api/routes/collection.py:43-51`).

### Classification & severity
UI/UX and product change (owner D7 reversed), P2. Contract change: `/api/collection/*` is removed.

### Proposed solution
Delete the mechanism outright (owner Q1).

### Files/components affected
- Deleted: `src/collectors/freeze.py`, `src/api/routes/collection.py`.
- Edited:
  - `src/api/app.py:255-271` (record_freeze, `_frozen`, `collection_frozen`), `:503` (router include);
  - `src/api/runner.py:95-104`;
  - `src/pipeline/preflight.py:93-127`;
  - `src/pipeline/source_selection.py:51-60`;
  - `src/scheduler/service.py:125-130, 308-327` (the `frozen` parameter, `_is_frozen`, `CollectionFrozen`);
  - `src/api/routes/hellowork.py:150-152, 179-181`;
  - `src/collectors/validation.py:1-20, 61-65, 109` (docstring and test ids);
  - `src/source_enablement.py:32-33` (docstring).

### Required changes
1. Delete the two modules and `app.include_router(collection.router)`.
2. `app.py`: drop the freeze recording and `_frozen`, and stop passing `frozen=` to `SchedulerService`.
3. `runner.start_run`: drop the `pipeline_allowed` check and the `CollectionFrozen` docstring line.
4. `preflight`: drop `frozen` and the `"france_travail" in frozen` branch. The FT check always runs, and
   `skip_reasons` no longer gets the freeze reason.
5. `source_selection.reason_key`: drop the `freeze.FROZEN_REASON: "frozen"` entry.
6. Scheduler: remove the `frozen` parameter, `_is_frozen`, its use in `trigger_manual` and in
   `_check_and_dispatch` (B1 deletes the latter anyway).
7. `hellowork.py`: remove the two `refuse_frozen` calls.
8. `validation.py`: remove the freeze criterion rows that cite `tests/test_collection_freeze.py::*`. Keep
   the per-collector criteria. Reword the docstring: validation is now a documentation record, with no
   runtime gate.

`settings.json` key `collection_freeze` is left in place and ignored (see Migration).

### Tests to add or modify
- Delete `tests/test_collection_freeze.py` (12 tests).
- Delete `tests/test_replay_harness.py::test_replay_runs_while_collection_is_frozen`.
- Remove the `freeze.ENFORCED` monkeypatches in:
  - `tests/test_collection_counts.py:95`
  - `tests/test_description_skill_tags.py:36`
  - `tests/test_job_list_persistence.py:53`
  - `tests/test_retired_sources.py:70`
  - `tests/test_run_outcome.py:196`
  - `tests/test_run_summary_labels.py:35`
  - `tests/replay/harness.py`
- Remove the autouse fixture `tests/conftest.py:236-243` and the `collection_freeze` marker (`pyproject.toml:133`).
- Update `tests/test_collector_validation.py` (no freeze ids).
- Update `tests/test_source_selection.py` (no `frozen` key).
- Update `tests/test_source_breaker.py` and `tests/test_settings_sources_api.py` where they referenced the freeze.
- **New, fails before:** `tests/test_collection_always_on.py`, with these tests:
  - `test_fresh_settings_file_collects_every_configured_source`: with an empty `settings.json` and the
    shipped config, the preflight `skip_reasons` contains no freeze reason, and `runner.start_run` does not
    raise.
  - `test_api_has_no_collection_routes`: `GET /api/collection/status` returns 404.
  - `test_hellowork_scan_route_does_not_refuse_with_409_on_a_fresh_install`: a mocked scanner is started.

### Migration / compatibility
- `collection_freeze` in `data/settings.json` is never read again. It is left untouched, because a user file
  is never rewritten for a dead key.
- Old frontends calling `/api/collection/status` get 404. `useCollectionFrozen` already treats a failure as
  "not frozen". The same commit series removes it (A3).

### Regression risks
A future unvalidated collector is no longer gated. Accepted by the owner (Q1); a collector is only added
`active: true` once implemented (`sources.yaml:4` policy).

### Acceptance criteria
- A fresh `settings.json` collects from FT API (when credentials exist), FT web and Indeed in the first run.
- No freeze code or route is left (`grep -rn "freeze" src` finds only unrelated words).

### Out of scope / follow-ups
None.

## A2 — Unofficial sources always on (backend)

### Problem statement
After the four reactivations, Indeed and HelloWork still stay off until their own switch is turned on: a
second gate.

### Evidence (commands + output)
Same script: `enabled after: {'indeed': False, 'hellowork': False}`.

### Root cause
- `src/app_settings.py:107` sets `UNOFFICIAL_CHOICE_SOURCES` and `:172-184` `unofficial_source_enabled`
  (off unless chosen).
- `src/source_enablement.py:74-82` makes the single rule depend on that choice.
- Consumers:
  - preflight `_indeed_not_chosen` (`src/pipeline/preflight.py:187-199`, `_INDEED_OFF`);
  - scheduler `when_opted_in` with `opted_in=` (`src/api/app.py:249-252, 277`);
  - D1 list hiding (`disabled_sources`);
  - `src/api/staged_sources.py:105`;
  - `record_observed_choices` at start (`src/api/app.py:235-247`).

### Classification & severity
Product change (plan rule I1 reversed), P2. Contract: `settings.json` `unofficial_sources*` keys are no longer
read.

### Proposed solution
- A source is on when `config/sources.yaml` provides it (owner Q2). HelloWork: listed. Others: `active: true`.
- Remove the choice concept and the observed-choice recording.

### Files/components affected
- `src/app_settings.py`: docstring `:8-13`, `:60-184`.
- `src/source_enablement.py`.
- `src/pipeline/preflight.py:107-125, 187-199`.
- `src/pipeline/source_selection.py:51-60`.
- `src/api/app.py:233-252, 277`.
- `src/scheduler/service.py:122-138, 558-575` (`opted_in`, `when_opted_in`).
- `src/collectors/indeed.py:9` (docstring).
- `config/sources.yaml:76-79` (comments).
- `src/api/routes/sources.py:5-6, 60-165`: the overview and choice routes are deleted here, not in A3,
  because they import the `app_settings` symbols this commit deletes (Red Team F3). The breaker routes stay.

### Required changes
0. Delete `GET /api/sources/overview`, `PUT /api/sources/{name}/choice`, `SourceChoiceIn`, `_chosen`,
   `_access_class` and `_last_run_by_source` from `src/api/routes/sources.py`, and update its module
   docstring.

   Until A3, the frontend `SourcesCard` calls routes that answer 404. Its tests mock the API, so the commit
   is green, and A3 lands in the same push.
1. `app_settings.py`: delete:
   - `UNOFFICIAL_LEGACY_ENV`, `UNOFFICIAL_CHOICE_SOURCES`;
   - `set_unofficial_source`, `unofficial_source_chosen_at`, `unofficial_source_choice`;
   - `record_observed_choices`, `unofficial_source_enabled`.

   Update the module docstring.
2. `source_enablement.source_enabled`: return `source_configured(source, config_dir)`. Keep the
   `settings_path` parameter as unused for one release, so call sites need no edit, and document it.
   `_known_sources`: the `sources.yaml` names **plus a kept constant**
   `CONFIG_OPT_OUT_SOURCES = ("hellowork", "indeed")`, which replaces `UNOFFICIAL_CHOICE_SOURCES` in this
   function only (Red Team F5).

   This keeps the expert opt-out behaving like the old switch. Deleting the `hellowork` entry from
   `sources.yaml` leaves `hellowork` a *known* source that is off, so `disabled_sources` still hides its
   stored offers (D1, except saved or tracked ones). Without the constant those offers would become
   "unknown" and only age out (`src/api/routes/jobs.py:352` onward).

   Delete `switched_off_sources`, which has no `src` caller. Rewrite the D1 docstring paragraph: a source is
   off only by configuration.
3. Preflight: delete `_indeed_not_chosen` and `_INDEED_OFF`. `reason_key` drops `indeed_off`.
4. `app.py`: delete the `record_observed_choices` block and `_opted_in`.
5. Scheduler: delete the `opted_in` parameter and the `when_opted_in` handling (B1 removes policies
   entirely; A2 maps `when_opted_in` to `run_once_per_day` so A stays green until B).
6. `config/schedules.yaml`: `hellowork_daily` gets `startup_policy: run_once_per_day` in A (B changes it again).

### Tests to add or modify
- Rewrite:
  - `tests/test_source_enablement.py`: unofficial sources follow the configuration only, and an explicit
    stored `false` is ignored. **New tests:**
    - `test_a_stored_off_choice_no_longer_turns_a_source_off`, which fails before;
    - `test_removing_the_hellowork_entry_still_hides_its_stored_offers`: with no `hellowork` entry in a temp
      `sources.yaml`, `"hellowork" in disabled_sources(...)`.
  - `tests/test_app_settings.py`: remove the choice tests.
  - `tests/test_pipeline_preflight.py`: drop the `indeed_off` cases; add
    `test_indeed_is_collected_without_a_choice`.
- Update:
  - `tests/test_settings_sources_api.py`: delete the overview and choice tests here, and keep
    `test_status_says_when_the_next_run_is` until B1;
  - **new:** `test_sources_overview_and_choice_routes_are_gone` returns 404, and
    `POST /api/sources/{name}/breaker/reset` still works (`tests/test_source_breaker.py`);
  - `tests/test_staged_sources.py`, `tests/test_hellowork_persistence.py`;
  - `tests/test_orchestrator_preset_config.py`, `tests/test_run_outcome.py`;
  - `tests/test_scan_rate_limit.py`, `tests/test_scheduler_local_time.py`, `tests/test_shipped_schedules.py`;
  - `tests/test_source_selection.py`.

  All of these reference `unofficial_sources`, `UNOFFICIAL_CHOICE_SOURCES` or `when_opted_in`.

### Migration / compatibility
- `unofficial_sources`, `unofficial_sources_chosen_at` and `unofficial_sources_observed_at` stay in
  `settings.json`, unread.
- An upgraded install that had declined Indeed or HelloWork **starts collecting them**. This is the owner's
  choice (Q2).
- Offers hidden by D1 for a switched-off source reappear in lists. That is the documented D1 behaviour when
  a source is turned back on.
- `INDEED_API_KEY` no longer matters.

### Regression risks
- More traffic to Indeed and HelloWork, with a risk of 403/429. The existing safeguards cover it: the first
  403/429 stops Indeed's searches for the run, the HelloWork 429 cooldown, and the circuit breaker.
- A daily HelloWork scan of about 30 minutes runs only until B lands. After B it runs only on demand.

### Acceptance criteria
`source_enabled("indeed"|"hellowork", config, settings)` is True for any `settings.json` with the shipped
config. Indeed is collected by a run with no settings written.

### Out of scope / follow-ups
None.

## A3 — Remove Settings › Sources and the freeze UI (frontend + the routes they used)

### Problem statement
- The section offers reactivation, opt-in switches, a manual breaker reset and wrong "0 retenues" counts.
- The freeze notice appears on Settings and on the Dashboard.

### Evidence (commands + output)
- `frontend/src/pages/Settings.tsx:3,15,18`.
- `components/settings/SourcesCard.tsx` (203 lines).
- `components/CollectionFreezeNotice.tsx`, rendered at `Settings.tsx:15` and `Dashboard.tsx:588`.
- `hooks/useCollectionFrozen.ts`.
- Dashboard: `:13, 214-220, 489, 545, 583`.
- `utils/scannerControl.ts:12-15, 37-52`.
- `Onboarding.tsx:143` uses `SourcesCard`.

### Root cause
UI for the mechanisms removed in A1 and A2.

### Classification & severity
UI/UX, P2. The backend routes behind it were already removed in A2 (F3); their only consumer is
SourcesCard.

### Proposed solution
Delete the section and every freeze surface. Keep the breaker routes (owner Q11).

### Files/components affected
- Deleted:
  - `components/settings/SourcesCard.tsx`, `components/CollectionFreezeNotice.tsx`;
  - `hooks/useCollectionFrozen.ts`;
  - `components/__tests__/CollectionFreezeNotice.test.tsx`, `pages/__tests__/Dashboard.frozen.test.tsx`.
- Edited:
  - `pages/Settings.tsx`, `components/index.ts:40`;
  - `components/settings/index.ts`, `queryKeys.ts` (`SOURCES_QUERY_KEY`);
  - `pages/Dashboard.tsx`, `utils/scannerControl.ts`;
  - `api/sources.ts:160-211` (overview, choice, breaker reset helper, collection status, reactivate and
    their types);
  - `test/apiFixtures.ts:213`, `test/axe.test.tsx:16`;
  - `locales/fr/translation.json` (`settings.sources.*` **except `names`**, `collection.frozen.*`,
    `dashboard.run.paused`, `sourceStatus.reason.frozen` / `indeed_off`).
- Backend: none. The routes were moved to A2 (F3).

### Required changes
1. Remove `SourcesCard` from Settings.
2. Remove the freeze notice from Settings and the Dashboard.
3. Dashboard:
   - drop `useCollectionFrozen` and `useCollectorFrozen`;
   - `runBlocked = runPending || isAlreadyRunning`;
   - the run label no longer has a paused variant;
   - remove the `frozen` prop of `ScannerStatusCard` and its argument to `scannerControl`.
4. `scannerControl`: remove the `frozen` parameter and the comment lines 12-15.
5. Remove the API helpers and types that have no caller left.
6. (Moved to A2, F3.)
7. Delete the i18n keys that become unused. `npm run i18n:check` must report 0 unused keys.

A4 handles the Onboarding sources step, in the same push.

### Tests to add or modify
- `pages/__tests__/Settings.test.tsx`: delete the source tests (`:153-268`).
- `ScannerStatusCard.test.tsx`: drop the frozen cases.
- `Dashboard.runEnd.test.tsx`: check that the run button is enabled with no `/collection/status`.
- **New, fails before:** in `Settings.test.tsx`, `it('shows no Sources section and no collection-paused notice')`.
- Backend: none (moved to A2, F3).

### Migration / compatibility
None beyond A1/A2.

### Regression risks
- The user loses the per-source "last search" view. #345 F1 plans a one-line source-health summary on the
  Dashboard.
- The breaker can no longer be reset by hand from the UI; it resumes on its own (Q11).

### Acceptance criteria
- No "Réactiver", "Collecte en pause" or source switch anywhere in the UI.
- The Dashboard run button is enabled on a fresh install.

### Out of scope / follow-ups
The "0 retenues" per-source count bug (`orchestrator.py:1395-1402`, unverified cause) disappears with the
section. Any per-source count shown later is #345 F1's.

## A4 — Wizard without Sources and Modèle; model card removed; auto-download at start

### Problem statement
- The wizard has a Sources step (the opt-in switches) and a Rapprochement step (model download).
- The Paramètres model card is informative only.
- Owner Q8 and Q10.

### Evidence (commands + output)
- `frontend/src/pages/Onboarding.tsx:15` `STEPS = ['welcome','profile','sources','model','background','done']`,
  `:143-144`.
- `components/settings/ModelDownloadCard.tsx`.
- `src/app_settings.py:57` `ONBOARDING_MAX_STEP = 5`; `onboarding_state` maps an out-of-range step to 0
  (`:206-208`).
- `src/embeddings/model_download.py:1-9`: the pipeline downloads the model itself when it is missing, and
  falls back to rules only.

### Root cause
Product simplification.

### Classification & severity
UI/UX, P2. Contract: the onboarding step range changes from 0..5 to 0..3 (B3 makes it 0..2).

### Proposed solution
- `STEPS = ['welcome','profile','background','done']`.
- Stored steps above the maximum are **clamped** to the maximum. They are not reset to 0, because every step
  after the profile is skippable.
- The backend starts the model download once at start when the model is missing.

### Files/components affected
- `frontend/src/pages/Onboarding.tsx`.
- Deleted: `components/settings/ModelDownloadCard.tsx` and `components/settings/__tests__/ModelDownloadCard.test.tsx`.
- `settings/index.ts`, `queryKeys.ts` (`EMBEDDING_MODEL_QUERY_KEY`).
- `api/sources.ts:120-138` (embedding helpers and types).
- `pages/Settings.tsx`.
- `locales` (`settings.model.*`, `onboarding.steps.sources`, `onboarding.steps.model`).
- `src/app_settings.py:57, 198-236`.
- `src/api/app.py` (lifespan).
- `src/embeddings/model_download.py` (a module flag `AUTO_DOWNLOAD = True`).
- `tests/conftest.py` (an autouse fixture sets it to False).

### Required changes
1. Onboarding: drop the two steps and their imports.
2. `ONBOARDING_MAX_STEP = 3`.
3. `onboarding_state`: a stored int step greater than the maximum returns the maximum. Booleans, negatives
   and non-ints still return 0.
4. `update_onboarding` still refuses steps greater than the maximum.
5. Lifespan, after the scheduler starts:
   - when `model_download.AUTO_DOWNLOAD` is set, create `app.state.model_downloader = ModelDownloader()` and
     call `.start()`, which is a no-op when the model is ready. There is no other condition (Red Team F8):
     - no delete-all condition: at A4 time, a pending delete-all already returns from the lifespan before
       the scheduler starts (`src/api/app.py:112-123`), and C3's guard never blocks a start;
     - no erasure condition: the model lives in the Hugging Face cache, not under `data/`, so an erasure
       neither touches it nor is affected by it;
   - wrap it in try/except and log;
   - `routes/embedding_model.py` reuses `app.state.model_downloader`, as it does today.
6. Delete the model i18n keys.

### Tests to add or modify
- `tests/test_onboarding_api.py:47-55`:
  - complete with `step: 3`;
  - `{"step": 4}` is invalid;
  - **new:** `test_an_old_stored_step_is_clamped_to_the_last_step`: a stored step 5 reads as 3; fails before
    (reads 0).
- **New:** `tests/test_embedding_model_download.py::test_app_start_downloads_a_missing_model_once`: with
  `AUTO_DOWNLOAD` True and a fake `fetch`, starting the app starts one download; with the model ready, none.
- `Onboarding.test.tsx`: drop the sources/model expectations; check `resumes at the stored step` with the new
  indices.
- `Settings.test.tsx`: there is no model card.

### Migration / compatibility
Stored onboarding step remap (Red Team F7). The rule is: a stored step above the new maximum reads as the
maximum, which is "done".

| Stored step (before #344) | Meaning then | After A4 (welcome 0, profile 1, background 2, done 3) | After B3 (welcome 0, profile 1, done 2) |
|---|---|---|---|
| 0 | welcome | 0 welcome | 0 welcome |
| 1 | profile | 1 profile | 1 profile |
| 2 | sources | 2 background | 2 done |
| 3 | model | 3 done | 2 done |
| 4 | background | 3 done (clamped) | 2 done |
| 5 | done | 3 done (clamped) | 2 done |

A step written between A4 and B3 (2 = background, 3 = done) reads as 2 (done) after B3. Booleans,
negatives and non-integers read as 0, as today.
- An install with a missing model now downloads about 470 MB in the background at start, with no UI. Its
  progress shows in the backend log.

### Regression risks
- The background download competes with the first run for bandwidth. The Hugging Face cache locks files, so
  no corruption is expected (`model_download.py` checks sha256 and deletes bad files).
- A test downloading the model for real: the conftest flag prevents it.

### Acceptance criteria
- The wizard shows Bienvenue → Votre recherche → Recherche quotidienne → Terminer (B3 drops the third).
- A missing model starts downloading at backend start.

### Out of scope / follow-ups
The `/welcome` redirect trap stays in #345 F6.

## A5 — Docs for push A

### Problem statement
The ADRs and the README describe the freeze and the opt-in.

### Evidence (commands + output)
`docs/adr/0032-temporary-collection-freeze.md`; `docs/adr/0036-job-sources.md` (I1);
`docs/collector-validation.md`; `README.md:59, 68, 125-147, 442`.

### Root cause
The docs follow the removed behaviour.

### Classification & severity
Docs.

### Proposed solution
1. **New ADR 0037**, "Every source on, manual searches, simpler privacy actions". It records Q1–Q11 (and
   B5 adds Q12), supersedes 0032, and amends 0036's I1.
2. ADR 0032 gets a "Superseded by 0037" status line. Add an entry in `docs/adr/README.md`.
3. README:
   - remove the opt-in text and the `unofficial_sources` rows;
   - **terms notice (Q3, README only):** extend the limitations section (`:442`) with one paragraph.
     Indeed and HelloWork offer no access for applications, Indeed's terms forbid automated access, the
     sites may block the app for a while, and personal local use only;
   - **expert opt-out:** set `active: false` for Indeed, or delete the `hellowork` entry, in
     `config/sources.yaml` (an edited file survives updates, `src/upgrade/config_migration.py`).
4. `docs/collector-validation.md`: validation records stay, with no freeze.

### Files/components affected
`docs/adr/0037-*.md` (new), `docs/adr/0032-*.md`, `docs/adr/0036-*.md`, `docs/adr/README.md`, `README.md`,
`docs/collector-validation.md`, `docs/architecture.md`.

### Required changes
As above.

### Tests to add or modify
None. `tests/test_no_personal_profile_in_tests.py` is unaffected.

### Migration / compatibility
None.

### Regression risks
None.

### Acceptance criteria
`grep -rn "freeze\|unofficial_sources" README.md docs/architecture.md` finds only the ADR history.

### Out of scope / follow-ups
None.

---

## B1 — The scheduler dispatches nothing on its own

### Problem statement
- Owner Q9: there must be no automatic search.
- Today the scheduler runs `pipeline_daily` and `hellowork_daily` once per local "day" from `daily_time`.
  It also retries failures, resumes interrupted scans and resumes scans whose 429 cooldown has passed.

### Evidence (commands + output)
- `src/scheduler/service.py:1-60` (docstring), `:174-193` (`start` launches `_loop`).
- `:355-472` (`_loop`, `_tick`, `_check_and_dispatch`).
- `:524-617` (background, period, policy, retry).
- `config/schedules.yaml:39-60`.
- `src/api/app.py:272-283`.

### Root cause
Design (#76, #80, #288). Reversed by the owner.

### Classification & severity
Product change, P2. Contract: the `/api/scheduler/status` response drops `daily`, `due`, `next_run_at` and
`background`; `startup_policy` becomes informational.

### Proposed solution
Keep `SchedulerService` as the **manual dispatcher**: seed definitions, recover stale executions,
`trigger_manual`, `resume_source`, `adopt_pipeline_run`, `pause_all`/`resume_all`, the after-scan hook and
execution records. Delete everything automatic.

### Files/components affected
- `src/scheduler/service.py`, `src/scheduler/models.py:16`.
- `src/api/app.py:233-283`.
- `src/api/routes/scheduler.py` (docstrings).
- `src/app_settings.py:15-17, 185-260` (background).
- `src/api/routes/settings.py:28-31, 73-100` (`/background`).
- `config/schedules.yaml`.
- `README.md:60, 109-147` (B5).

### Required changes
1. `start()`: seed and recover only; no `_loop` thread.
2. Delete:
   - `_loop`, `_tick`, `_scan_running`, `_check_and_dispatch`, `_next_attempt`;
   - `_background*`, `_next_period_start`, `_completed_since`, `_period_start`, `_policy`;
   - `POLL_INTERVAL`, `MAX_RETRY_BACKOFF_SECONDS`, `COMPLETED_RUN_GRACE`;
   - `period_start`, `retry_backoff_seconds`;
   - the `background`, `tz` and `opted_in` constructor parameters;
   - `_resumed_checkpoints`.
3. Failed-attempt numbering in `trigger_manual` and `adopt_pipeline_run` uses `_utc_day_start(now)`.
4. Rewrite the module docstring: manual dispatch only.
5. `get_status()` returns `{"schedules": [{id, source_id, label, enabled, startup_policy, is_running,
   last_execution}], "paused": bool}`.
6. `app_settings`: delete `BACKGROUND_DEFAULTS`, `parse_daily_time`, `background_settings` and
   `update_background_settings`. Update the docstring.
7. Routes: delete `GET/PUT /api/settings/background` and `BackgroundSettingsIn`.
8. `schedules.yaml`:
   - both entries `startup_policy: disabled`;
   - labels "Search" and "HelloWork scan";
   - comments say manual only;
   - **ids unchanged** (`pipeline_daily` is required by `src/upgrade/config_migration.py:75` and by the DB
     rows).
9. Tray `Pause scans`: keep it. Reword its notification to "Scans paused: running scans stop at their next
   checkpoint." (`src/launcher/tray.py:174-175`). Manual triggers do not check `_paused`.

### Tests to add or modify
- Delete:
  - `tests/test_scheduler_retry_policy.py` (12), `tests/test_scheduler_local_time.py` (12);
  - `tests/test_scheduler_pipeline_daily.py` (17, keeping any test of `adopt_pipeline_run` or the after-scan
    trigger by moving it to `test_scheduler_service.py`);
  - `tests/test_shipped_schedules.py::test_a_chosen_source_scans_once_a_day`.
- In `tests/test_scheduler_service.py` (49), delete the tick, startup, retry and period tests and keep
  manual trigger, pause/resume, recovery, after-scan and execution history.
- `tests/test_scheduler_pause_resume.py` (15): keep; adapt the constructor.
- `tests/test_settings_sources_api.py::test_status_says_when_the_next_run_is`: delete the file once it is empty.
- `tests/test_app_settings.py`: drop the background tests.
- **New, fail before:**
  - `test_shipped_schedules.py::test_no_schedule_runs_on_its_own`: start the service with the shipped yaml,
    advance the fake clock past several days, and check that no handler is dispatched and no execution is
    recorded;
  - `test_settings_background_route_is_gone`: 404.

### Migration / compatibility
- `settings.json` `background` is left unread.
- DB `schedule_definitions` rows are upserted from the yaml at start (`storage.seed_from_yaml`). An upgraded
  install whose `schedules.yaml` the user edited keeps their file, but the code no longer reads policies, so
  nothing runs anyway.
- Executions found `running` at start become `interrupted`, as today, and the HelloWork card offers Resume.
- The reviewer asked two questions, answered here:
  - The 2.x shipped `schedules.yaml` already counts as "edited" for the config migration, because
    `KNOWN_RELEASED_DEFAULTS` (`src/upgrade/config_migration.py:44-46`) holds only v1.0.0 hashes. The
    updater therefore keeps an installed 2.x file rather than replacing it. That is harmless after B1,
    because no code reads `startup_policy` any more, and the ids are unchanged.
  - `startup_policy: disabled` does not block manual triggers. `trigger_manual` checks only `enabled`
    (`src/scheduler/service.py:328-329`), which stays `true`.

### Regression risks
- An interrupted or rate-limited HelloWork scan no longer resumes on its own. The user clicks Resume, and
  `scannerControl` already shows it.
- A failed search is no longer retried. The user clicks again.

### Acceptance criteria
Leaving the app open for days starts no search and no scan.

### Out of scope / follow-ups
Notification categories that assumed background runs ("source_paused") still fire for manual runs; no change.

## B2 — No start with Windows; remove an existing entry at the next launch

### Problem statement
Owner Q9: the app must not start with Windows, and an existing entry is removed.

### Evidence (commands + output)
- `src/launcher/autostart.py` (HKCU Run value `FindYourJobWithAI`).
- Tray menu "Start with Windows" (`src/launcher/tray.py:204-208, 236-237`).
- CLI `autostart on|off` (`src/launcher/__main__.py:14, 51, 92-110`).
- `GET/PUT /api/settings/autostart` (`src/api/routes/settings.py:119-155`).
- `components/settings/AutostartSwitch.tsx` inside `BackgroundCard`.
- The uninstaller runs `autostart off` (`packaging/windows/FindYourJob.iss:105-106`).

### Root cause
Design (R-Q3).

### Classification & severity
Product change, P2. Contract: the autostart API route is removed.

### Proposed solution
- Keep `Autostart` only to **remove** this installation's value.
- `TrayApp.run()` calls `self.autostart.disable()` once, before starting the launcher (Red Team F6). The
  call sits inside `if self.autostart.supported:`, wrapped in `try/except Exception` that logs through
  `self.launcher.out`.
  - The guard matters because `Autostart.disable()` (`src/launcher/autostart.py:65-72`) catches only
    `OSError`. Off Windows, `import winreg` raises `ModuleNotFoundError`, and a source checkout has no
    `runtime/pythonw.exe`; `supported` is False in both cases.
  - `disable()` only removes a value that starts *this* installation, which is its existing behaviour.

### Files/components affected
- `src/launcher/autostart.py`: drop `enable`, keep `enabled`/`disable`/`supported`, update the docstring.
- `src/launcher/tray.py`.
- `src/launcher/__main__.py`: `autostart` accepts only `off`, kept for the uninstaller.
- `src/api/routes/settings.py`.
- `packaging/windows/FindYourJob.iss` (unchanged, still `autostart off`).
- Frontend `AutostartSwitch.tsx` is deleted in B3.

### Required changes
As above. The tray menu loses the item. Log "Start with Windows removed" when a value was removed.

### Tests to add or modify
- `tests/test_launcher.py:38-80`: keep the command, never-removes-another-installation and refused-outside
  tests; delete the round trip of `on`.
- **New, fails before:**
  - `test_tray_start_removes_this_installations_start_up_entry`, using the injectable read/delete;
  - `test_tray_start_survives_a_failing_or_unsupported_autostart`: `supported` False means no call, and a
    `delete` that raises `ModuleNotFoundError` is logged and the tray still starts.
- `tests/test_launcher_tray.py`: the menu has no "Start with Windows".
- `tests/test_settings_autostart_api.py`: delete (7), plus a new 404 assertion.

### Migration / compatibility
At the first launch of the new version, an existing entry for this installation is removed. Another copy's
value is left alone.

### Regression risks
A user who relied on sign-in start must open the app by hand. That is the owner's decision.

### Acceptance criteria
After one tray launch, HKCU Run holds no value for this installation (checked with the injected registry
functions).

### Out of scope / follow-ups
None.

## B3 — Frontend: Paramètres without background cards; wizard without the daily step; no "next run"

### Problem statement
- `BackgroundCard` (on/off, daily time, autostart) and `DailyRunsCard` describe runs that no longer exist.
- The wizard's "Recherche quotidienne" step and its done text promise a daily search, and so does the Today
  card's "Prochaine recherche".

### Evidence (commands + output)
- `Settings.tsx:16-17`.
- `components/settings/{BackgroundCard,DailyRunsCard,AutostartSwitch}.tsx`.
- `Onboarding.tsx:9, 15, 145`.
- `onboarding.done.body`: "L'application cherche désormais d'elle-même une fois par jour…".
- `components/TodayCard.tsx:19-23, 47` (`dashboard.today.nextRun`).

### Root cause
Follows from B1 and B2.

### Classification & severity
UI/UX, P2.

### Proposed solution
1. Delete the three components and their tests.
2. Wizard `STEPS = ['welcome','profile','done']`; `ONBOARDING_MAX_STEP = 2` (same clamp).
3. New done text: "Lancez la recherche quand vous le souhaitez ; elle peut durer plusieurs minutes."
4. The Today card drops the next-run line and its scheduler query.
5. Remove `getSchedulerStatus`, `ScheduleStatus` fields `daily`/`due`/`next_run_at`/`background`,
   `getBackgroundSettings`/`updateBackgroundSettings`, the autostart helpers, `runScheduleNow` if unused,
   and their query keys.
6. Delete the `settings.background.*`, `settings.runs.*`, `dashboard.today.nextRun` and
   `onboarding.steps.background` keys.

### Files/components affected
- `frontend/src/pages/{Settings,Onboarding}.tsx`, `components/TodayCard.tsx`.
- `components/settings/*` (as listed).
- `api/sources.ts:60-160`.
- `test/axe.test.tsx:23`.
- `locales`.
- `src/app_settings.py:57`.

### Required changes
As above. Settings subtitle: "Vos données sur cet ordinateur."

### Tests to add or modify
- `Settings.test.tsx:110-151`: delete.
- `AutostartSwitch.test.tsx`: delete.
- `TodayCard.test.tsx`: there is no next-run line.
- `Onboarding.test.tsx`: three steps; `the last step can start the first search` stays.
- `tests/test_onboarding_api.py`: maximum 2, clamp test updated.
- **New, fails before:** `it('Paramètres shows only Données and Effacer mon activité')`. It asserts the card
  headings, so it fails before C1–C3 too; it is written in B3 against the then-current set and tightened in C3.

### Migration / compatibility
Stored step 2 or more reads as 2 ("done"). See the remap table in A4 (F7).

### Regression risks
None beyond B1.

### Acceptance criteria
No text mentions a daily or automatic search (`grep -i "quotidien\|chaque jour\|d’elle-même" locales`
finds none in the remaining keys).

### Out of scope / follow-ups
None.

## B4 — One click: the user's search, then the HelloWork scan, then a follow-up search (Q12 refined)

### Problem statement
- Without a schedule, HelloWork would be scanned only from its own dashboard button, which #345 F1 plans to
  remove. HelloWork would then never be collected.
- Owner, 2026-12-06: **"Scan after search (Recommended)"**. With one click, the user's search runs. When it
  ends, whatever its outcome, the HelloWork scan starts. When the scan ends, the existing after-scan hook
  starts the follow-up search.

This replaces the first answer, "Search + background scan". The Red Team (F1) showed that running the scan
during the search makes them compete for `jobs.db`.

### Evidence (commands + output)
- `config/sources.yaml:102-119`: HelloWork is `active: false`, decoupled from the pipeline.
- `src/api/staged_sources.py:82-110` and `src/pipeline/orchestrator.py:624-641`: the pipeline only snapshots
  staged offers.
- `src/api/routes/pipeline.py:75-91`: `POST /api/pipeline/run` calls `runner.start_run`, then
  `scheduler.adopt_pipeline_run(run_id)`.
- `src/scheduler/service.py`:
  - `:474-503`: `adopt_pipeline_run` reserves a `trigger="manual"` execution and dispatches it with
    `work=lambda: wait(run_id)`, so the dispatch thread ends exactly when the user's run ends;
  - `:617-660` onward: `_dispatch` / `run()` record the outcome;
  - `:726-760`: after a *scan* completes, the after-scan hook starts the pipeline through
    `_start_pipeline_after_scan` → `trigger_manual(defn.id, trigger="after_scan")`
    (`:505-522`), when no other handler is busy and no pipeline run is in progress.
- Concurrency evidence that rules out an overlap:
  - `src/scheduler/service.py:726-733` (sustained "database is locked");
  - `src/hellowork/scanner.py:336-345`: a locked `insert_job` skips the offer;
  - `src/hellowork/scanner.py:260-270`: a locked `create_scan_run` fails the scan.
- `src/scheduler/handlers.py:76-84, 105-130`: `_scanner_dispatch` calls `scanner.run_scan()`, which resumes an
  interrupted checkpoint itself. The handler exposes `is_running`, `is_paused` and `rate_limited_until`.

### Root cause
HelloWork's ~30-minute scan is decoupled from the pipeline by design, and B1 removes the schedule that
started it.

### Classification & severity
Behaviour, P2. No contract change: the `POST /api/pipeline/run` request and response are unchanged.

### Proposed solution
1. **New method `SchedulerService.start_scans_with_search() -> dict[str, str]`.** It loops over every
   handler except `pipeline` (today only `hellowork`) and returns, per source, the execution id or why it was
   left alone. A source is left alone when:
   - the scheduler is paused (tray "Pause scans");
   - the handler is running;
   - the user paused it (`is_paused`): the user resumes it from its card;
   - its `rate_limited_until` marker is in the future (an ISO time; a past or unparsable marker does not
     block);
   - it has no enabled schedule definition.

   Otherwise it calls `trigger_manual(defn.id, trigger="with_search")`. It catches `RuntimeError` and
   `ValueError` and never raises.
2. **Chain it after the user's search, inside the scheduler.**
   - `_dispatch` gets a keyword parameter `start_scans_after: bool = False`. Only `adopt_pipeline_run`
     passes `True`.
   - In `run()`, after the outcome is recorded (completed, failed, interrupted, or an exception, so in the
     `finally` after `storage.close()` or right before it), call `self.start_scans_with_search()` when
     `start_scans_after` is set and `self._stop_event` is not set (no scan is started during shutdown).
     Wrap it in try/except with logging.
   - "Whatever its outcome" follows the owner's wording: a failed search still lets HelloWork be collected.
3. **The follow-up search is started only by the scheduler, never through the route** (Red Team F10). The
   existing after-scan hook calls `trigger_manual(..., trigger="after_scan")`, which dispatches through
   `PipelineHandler.dispatch()`, not `adopt_pipeline_run`, so `start_scans_after` stays False. **Rule: a
   follow-up (`after_scan`) search never starts another scan.** This prevents a loop
   (search → scan → search → scan …).
4. **`POST /api/pipeline/run` changes nothing.** It already calls `adopt_pipeline_run`. `runner.start_run`
   raises (409) when a run is already in progress, so a started run always gets its adopted execution. If
   `adopt_pipeline_run` returns None (no enabled pipeline definition), no scan is chained, and the log says
   so.
5. Timeline for the user:
   1. the user's search runs (about 4 minutes) and snapshots the offers staged by the previous scan;
   2. then the HelloWork scan runs (about 30 minutes), alone on `jobs.db`;
   3. then the follow-up search adds the newly staged HelloWork offers.

   At no point does a scan overlap a search started by this chain.

### Files/components affected
- `src/scheduler/service.py`: the new method, the `_dispatch` parameter and the `adopt_pipeline_run` call;
  about 45 lines.
- `src/scheduler/models.py:28`: the `trigger` comment gains `"with_search"`.
- No change to `src/api/routes/pipeline.py`.

### Required changes
As above. B1 must keep `adopt_pipeline_run`, `_dispatch`'s after-scan hook and `_start_pipeline_after_scan`;
B1's section already lists them as kept.

### Tests to add or modify
All new, in `tests/test_scheduler_service.py`, with the file's fake handlers and a fake runner whose `wait`
blocks on an event. Each fails before, because no such method or chaining exists.
- `test_a_users_search_starts_the_hellowork_scan_only_after_it_finished`:
  1. `adopt_pipeline_run(run_id)`; while the fake run is still running, the HelloWork handler has **not**
     been dispatched;
  2. release the run; the handler is dispatched once;
  3. `schedule_executions` holds a `trigger == "with_search"` row.
- `test_a_failed_search_still_starts_the_scan`: the fake `wait` reports a failure, and the scan still starts.
- `test_a_follow_up_search_never_starts_another_scan`:
  1. a completed fake scan triggers the after-scan pipeline (`trigger == "after_scan"`);
  2. when that run ends, the HelloWork handler is **not** dispatched again;
  3. exactly one scan execution exists.
- `test_start_scans_with_search_leaves_running_paused_and_rate_limited_scans_alone`: three cases, no
  dispatch, reasons returned.
- `test_an_expired_rate_limit_marker_does_not_block`.
- `test_no_scan_is_chained_while_the_scheduler_is_paused_or_stopping`.
- `test_an_interrupted_scan_is_continued_by_the_chain`: the handler reports an `interrupted_checkpoint_id`,
  and dispatch goes through the same path.
- `test_the_completed_scan_starts_the_follow_up_search`: pins the existing after-scan hook, so B1 cannot
  remove it by accident.

API level, in `tests/test_pipeline_run_starts_hellowork.py` with `isolated_app`, a fake runner and fake
handlers:
- `test_run_now_chains_the_hellowork_scan_after_the_search`: `POST /api/pipeline/run` returns 200; the scan
  is dispatched only once the fake run has ended.
- `test_a_failing_chain_never_changes_the_runs_response`: `start_scans_with_search` raises, and the route
  still returns 200 with the `run_id`.

### Migration / compatibility
None.

### Regression risks
- **Remaining overlap that existed before and is not created by this chain.** A user can still click
  "Lancer la recherche" or "Scanner maintenant" while a scan runs (already possible today). The second
  search then runs during the scan, with the `jobs.db` contention described above. Both stores set
  `PRAGMA busy_timeout=5000` (`src/hellowork/staging.py:82`, `src/storage/sqlite.py:99`).

  This is not made worse here. Proposed follow-up: grey out "Lancer la recherche" while a HelloWork scan
  runs. That touches the Dashboard, which is #345 F1's.
- HelloWork offers arrive about 30–35 minutes after the click, through the follow-up search. Until then the
  list shows the previous scan's HelloWork offers.
- A user who quits the app during the scan: the scan is interrupted, and the next click's chain continues
  it from its checkpoint.
- A HelloWork 429 records `rate_limited`. The following clicks leave the scan alone until the cooldown
  passes.

### Acceptance criteria
- One click on "Lancer la recherche" starts the search at once.
- When the search ends, whatever its outcome, an idle HelloWork scan starts.
- When the scan completes, one follow-up search starts and includes HelloWork's offers.
- The follow-up search starts no further scan.
- A running, user-paused or rate-limited scan is left alone.
- No scan started by this chain overlaps a search started by it.

### Out of scope / follow-ups
Disable the run button while a HelloWork scan runs, in #345 F1 (see the risks above).

## B5 — Docs for push B

### Problem statement
The README and docs describe daily runs, `background` settings and Start with Windows.

### Evidence (commands + output)
`README.md:59-60, 68, 109-147, 246, 327`; `docs/windows-app.md`; `docs/windows-installer.md`;
`docs/reference.md`; `docs/architecture.md`.

### Root cause
The docs follow the removed behaviour.

### Classification & severity
Docs.

### Proposed solution
- ADR 0037: add the manual-only and no-autostart sections, plus Q12 as refined: when the user's search ends
  (whatever its outcome), an idle HelloWork scan starts; when it completes, one follow-up search adds its
  offers; a follow-up search never starts another scan; the scan and the search never run together in this
  chain.
- README: delete the "Daily search in the background" section and the schedule table rows. HelloWork is
  scanned after each manual search, and a follow-up search adds its offers about 30–35 minutes after the
  click. Remove `autostart on` (`:246`).
- Windows docs: the tray app no longer starts at sign-in, and an existing entry is removed.

### Files/components affected
As listed.

### Required changes
As above.

### Tests to add or modify
None.

### Migration / compatibility
None.

### Regression risks
None.

### Acceptance criteria
No doc promises an automatic run.

### Out of scope / follow-ups
None.

---

## C1 — Remove Apprentissage (pause / reset learning)

### Problem statement
The card offers a pause and a reset that the owner removes (Q4). The owner's install shows "paused", so
personalization is currently skipped.

### Evidence (commands + output)
- `components/settings/LearningCard.tsx`, `RecordedActivity.tsx`.
- `src/api/routes/privacy.py:3-6, 37-81`.
- `src/privacy/learning.py`.
- `src/pipeline/orchestrator.py:1348-1357` (`is_paused` skips personalization).
- `src/feedback/service.py:260-270` (`after_reset`).
- `src/api/app.py:519-524` (`/api/session` learning fields).
- `src/privacy/recorded.py`, whose only consumer is RecordedActivity.
- `src/storage/data_classes.py:95` (`RESET_CLEARED_TABLES`, used only by `learning.reset`).

### Root cause
Product removal.

### Classification & severity
UI/UX and behaviour, P2. Contract: `/api/privacy/learning*` and `/api/privacy/recorded` are removed, and
`/api/session` drops `learning_paused` / `learning_reset_at`.

### Proposed solution
1. Delete the pause/reset API, the module functions and the UI.
2. Personalization **always** runs: drop the `is_paused` branch.
3. **`after_reset`: owner decision 2026-12-06, "Keep honouring it (Recommended)"** (Red Team F2; see Q4 in
   the shared part). Keep honouring a reset marker **already stored** in `app_state.learning_reset_at`, as a
   read-only filter with no UI. Move `after_reset` and `_parse` into `src/feedback/service.py`
   as private helpers, and delete `src/privacy/learning.py`.
   - Reason: a user who pressed "Réinitialiser" asked for older signals to be forgotten, and ignoring the
     marker would silently bring them back into personalization.
   - No new marker can be written, so the filter is inert for everyone else.
   - "Effacer mon activité" still removes the signals themselves.
4. The DB columns `learning_paused` / `learning_reset_at` stay in the schema, so there is no migration.
   `app_state.set_learning_paused` and `mark_learning_reset` are deleted. A stored `learning_paused=1` is
   ignored.

### Files/components affected
- Frontend:
  - `components/settings/{LearningCard,RecordedActivity}.tsx` and `__tests__/RecordedActivity.test.tsx`
    (deleted);
  - `settings/index.ts`, `queryKeys.ts` (`LEARNING_QUERY_KEY`);
  - `api/journal.ts:115-141`;
  - `pages/Settings.tsx`;
  - locales (`settings.learning.*`).
- Backend:
  - `src/api/routes/privacy.py`;
  - `src/privacy/learning.py` and `src/privacy/recorded.py` (deleted);
  - `src/feedback/service.py`, `src/pipeline/orchestrator.py`;
  - `src/storage/app_state.py:7, 100-110`;
  - `src/storage/data_classes.py:9-10, 95-104`;
  - `src/api/app.py:519-524`.

### Required changes
As above. The `derived` docstring line in `data_classes.py` becomes "deleted by Erase my activity".

### Tests to add or modify
- Delete `tests/test_privacy_learning.py`. It includes `:87`, which reads `settings.learning.pauseHelp` and
  would fail on the removed key. Move `test_reset_marker_separates_same_second_signals` and
  `test_after_reset_compares_instants` to `tests/test_feedback_reaches_personalization.py`, adapted to the
  stored marker.
- Delete `tests/test_recorded_view.py`.
- **New, fail before:**
  - `test_a_stored_pause_no_longer_skips_personalization`: `learning_paused=1` in `app_state`, and the run
    applies personalization;
  - `test_learning_routes_are_gone`: 404 for `/api/privacy/learning` and `/api/privacy/recorded`;
  - `test_session_has_no_learning_fields`.
- `Settings.test.tsx:282-296`: delete.

### Migration / compatibility
- The owner's install (paused) starts personalizing from feedback again at the next search.
- An existing reset marker keeps filtering earlier signals (owner, 2026-12-06: "Keep honouring it"). No UI
  shows it and none can change it. "Effacer mon activité" removes the signals themselves.

### Regression risks
The ranking changes for paused installs. That is intended (Q4).

### Acceptance criteria
No Apprentissage UI or route. Personalization runs whatever `learning_paused` holds.

### Out of scope / follow-ups
The feedback hint "ne modifie pas encore votre classement" (`translation.json:390`) may now be wrong.
Propose an issue: check what personalization does with feedback and fix the text. Not changed here.

## C2 — Redo "Effacer mon activité"

### Problem statement
- The text is dense and mentions calibration (a developer tool) and the lab.
- It deletes older backups, and only one long sentence says so.
- The running state shows raw step names ("DB_ERASED").

### Evidence (commands + output)
- `components/settings/EraseCard.tsx:28-31, 79-110`.
- `settings.erase.help`: "…et les anciennes sauvegardes de la base. Aucune sauvegarde n'est faite avant."
- `src/privacy/erasure.py`:
  - `:411-428`: `_old_backups` takes every `data/backups/jobs-*.db` dated at or before the request,
    including the labelled pre-migration copies, and unlinks them;
  - `:506`: the copies check.
- `src/storage/migrations.py:126-128` refuses a backup while `ERASURE_PENDING` exists.
- `src/api/routes/privacy.py:86-152`.

### Root cause
UI wording and options.

### Classification & severity
UI/UX, P2. Contract: `POST /api/privacy/erase` no longer accepts `erase_calibration`.

### Proposed solution (Q5, Q6)
The card shows:

- one sentence of purpose;
- **"Ce qui est effacé"**:
  - vos offres enregistrées, masquées et consultées;
  - vos réponses sur les offres;
  - ce que l'application en a déduit;
  - **les sauvegardes de la base de données faites avant l'effacement (dossier data/backups)**;
- **"Ce qui est conservé"**:
  - les offres collectées;
  - votre profil et vos réglages;
  - votre suivi de candidatures, if the box is ticked;
- one checkbox, "Conserver mon suivi de candidatures", default on;
- one button opening one inline confirmation, whose text names the backups: "Effacer votre activité et les
  sauvegardes de la base faites avant ? C'est irréversible." Then "Effacer" or "Annuler".

The running text shows no step code: "Effacement en cours…". Blocked, retry and complete stay.

Backend:

- `EraseIn` drops `erase_calibration`. Pydantic ignores unknown fields by default, so an old client still
  works and calibration is kept.
- `Scope.erase_calibration` stays, default False, for internal use and existing tests.
- `purge_lab` / `confirm_lab` stay in the API (the owner allows it); the UI never sends them.

### Files/components affected
`frontend/src/components/settings/EraseCard.tsx`, `api/journal.ts:150-162` (`eraseActivity`),
`locales` (`settings.erase.*` rewritten; `eraseCalibration`, `purgeLab` and `confirmLab` deleted),
`src/api/routes/privacy.py:86-93`.

### Required changes
As above. Backup deletion itself is unchanged (Q6), and so are the verification steps.

### Tests to add or modify
- Replace `Settings.test.tsx:298-350` with:
  - `it('lists what is erased and kept, naming the database backups')`;
  - `it('has only the tracker option, on by default, and no calibration or lab option')`;
  - `it('erases after one confirmation that names the backups and sends keep_tracker only')`;
  - `it('shows a blocked erasure and retries it')` (kept).
- Backend: `tests/test_privacy_erasure.py` keeps its scope tests at module level. **New, fails before:**
  `test_the_api_ignores_erase_calibration_and_keeps_calibration_answers`.

### Migration / compatibility
None. An erasure in progress during the update resumes as today (`erasure.run` at start).

### Regression risks
The text must match the behaviour. A test asserts the backups line, and the backend copies check is
unchanged.

### Acceptance criteria
E4: a short erased/kept list, one confirmation, no calibration option, and backups named both in the list and
in the confirmation.

### Out of scope / follow-ups
None.

## C3 — Remove "Supprimer toutes les données de l'application"

### Problem statement
The owner removes it with all its code (Q7).

### Evidence (commands + output)
- `components/settings/DeleteAllCard.tsx`.
- `src/api/routes/privacy.py:164-287`.
- `src/privacy/delete_all.py` (288 lines).
- `src/api/app.py:112-123` (startup resume), `:380-406, 425` (`_delete_all_active`, `delete_all_lock`), and
  the `erasure_generation_header` check at `:382`.
- `src/launcher/core.py:48-52` (`SUPERVISED_ENV`, `RESTART_EXIT_CODE`).
- `src/launcher/run.py:39, 201-203, 360-370` (`INTENTIONAL_RESTARTS`).
- `src/api/app.py:514` (`app.state.supervised`).

The uninstaller does not use it. `FindYourJob.iss:134-150` has its own delete-data prompt.

### Root cause
Product removal.

### Classification & severity
UI and code removal, P2. Contract: `/api/privacy/delete-all*` is removed.

### Proposed solution
1. Delete the module, the routes, the middleware, the startup resume, the launcher restart-on-75 logic,
   and the UI.

   Also delete `SUPERVISED_ENV`, which has no other reader. It is set by `src/launcher/run.py:473-475`,
   read into `app.state.supervised` at `src/api/app.py:515`, and used only by
   `src/api/routes/privacy.py:211` (delete-all's restart). Remove all three ends.
2. **Pending procedure at upgrade:** keep a ~12-line startup guard in `app.py`, before the DB opens. When
   `<data folder parent>/DELETE_ALL_PENDING.json` exists:
   1. log a WARNING: "An earlier 'Delete all' did not finish; this version no longer finishes it. Nothing
      more is deleted. To remove the remaining data, uninstall and choose to delete the data, or delete the
      data folder.";
   2. when no erasure is pending, call `lab_suspension.resume(data_dir)` to remove the content-free
      `LAB_SUSPENDED` markers that procedure wrote. Otherwise the lab stays blocked;
   3. **rename** the state file to `DELETE_ALL_PENDING.abandoned.json`. It is kept as evidence, nothing is
      silently discarded, and the warning shows once. The file holds **no content** (no offers, profile or
      feedback). It holds **paths, sizes, counts and check results**, and a path may contain the Windows
      user name (`delete_all.py:1-6`);
   4. start normally.

   This needs no part of the old module.

   **Owner decision 2026-12-06 (Red Team F4): "Log + document (Recommended)".** The abandoned procedure is
   reported by the log line only. The personal data it had not yet deleted stays in the data folder, as do
   the logs, the backups and `config/*.local.yaml`. This is documented below and in ADR 0037. The
   uninstaller's "delete them too?" prompt (`packaging/windows/FindYourJob.iss:143-150`) can still delete all
   data.

### Files/components affected
- Frontend:
  - `components/settings/DeleteAllCard.tsx` (deleted);
  - `settings/index.ts`, `queryKeys.ts` (`DELETE_ALL_QUERY_KEY`);
  - `api/journal.ts:163-182`;
  - `pages/Settings.tsx`;
  - locales (`settings.deleteAll.*`).
- Backend:
  - `src/privacy/delete_all.py` (deleted);
  - `src/api/routes/privacy.py`;
  - `src/api/app.py`;
  - `src/launcher/core.py`, `src/launcher/run.py`;
  - `src/upgrade/config_migration.py:16` (docstring).
- Docs: `docs/architecture.md:91`.

### Required changes
As above. The `localStorage` key `fyj-delete-all-cleared` is no longer written. It is harmless and left.

### Tests to add or modify
- Delete `tests/test_privacy_delete_all.py` (15).
- Delete `tests/test_launcher.py::test_backend_asking_for_a_restart_is_restarted_on_its_port` and any other
  restart-code test.
- Delete `Settings.test.tsx:351-453`.
- **New, fail before:**
  - `tests/test_delete_all_removed.py::test_routes_are_gone` (404);
  - `test_a_leftover_pending_file_is_set_aside_once_and_the_app_starts`: the file is renamed, the
    `LAB_SUSPENDED` markers are removed, the DB opens, and a second start logs nothing.
- `Settings.test.tsx`: the final "only Données and Effacer mon activité" test (from B3) now asserts exactly
  two cards.

### Migration / compatibility
See the guard above. A backend that exits with code 75 (an old backend under a new launcher) is treated as
a crash and restarted per `backend_restarts`. That is acceptable, because a new backend never exits with 75.

### Regression risks
- A user loses the in-app "delete everything". The uninstaller prompt remains.
- **Residual personal data after an abandoned delete-all** (owner-accepted, F4). A delete-all that was
  pending (requested, then BLOCKED) when the app was updated is not finished. Whatever it had not deleted
  stays, and the only signal is the WARNING line in the backend log. This is reachable only if the old
  version's startup resume had not finished it before the update. Remedy: uninstall and choose to delete
  the data, or delete the folder by hand. ADR 0037 records it.
- `DELETE_ALL_PENDING.abandoned.json` keeps paths, which may include the Windows user name, but no content.
- The lab writers stay blocked if the guard is wrong; the test covers the markers.

### Acceptance criteria
- No delete-all code, route or UI.
- A leftover state file is handled once without deleting anything.

### Out of scope / follow-ups
None.

## C4 — Docs for push C

### Problem statement
ADR 0015 lists four privacy actions (pause, reset, erase, delete all).

### Evidence (commands + output)
`docs/adr/0015-privacy-retention-and-erasure.md`; `docs/architecture.md:91`;
`docs/design/learning-architecture-decisions.md` (historical, unchanged).

### Root cause
The docs follow the removed behaviour.

### Classification & severity
Docs.

### Proposed solution
- ADR 0037: add the privacy section (Q4–Q7), covering:
  - the stored reset date kept as a read-only filter (F2);
  - an abandoned pending delete-all: what stays, the log line, the `.abandoned.json` file holding paths but
    no content, and the uninstaller as the remedy (F4).
- ADR 0015: a status note saying it is amended by 0037. Only Erase remains; backups are deleted and said so;
  calibration is kept.
- README: privacy section.

### Files/components affected
As listed.

### Required changes
As above.

### Tests to add or modify
None.

### Migration / compatibility
None.

### Regression risks
None.

### Acceptance criteria
The docs describe one privacy action.

### Out of scope / follow-ups
None.

---

## Commit split and pushes

Each commit has its tests in it and is green on its own (§11.6).

| # | Commit (Conventional) | Push |
|---|---|---|
| A1 | `feat(collectors): remove the collection freeze` | A |
| A2 | `feat(sources): collect every configured source without an opt-in` | A |
| A3 | `feat(frontend): remove Settings › Sources and the collection-paused notice` | A |
| A4 | `feat(onboarding): drop the sources and model steps; download the model at start` | A |
| A5 | `docs(adr): every source on (ADR 0037), README terms notice` | A |
| B1 | `feat(scheduler): start searches and scans only on request` | B |
| B2 | `feat(launcher): stop starting with Windows and remove the entry` | B |
| B3 | `feat(frontend): drop the background cards, daily step and next-run line` | B |
| B4 | `feat(scheduler): scan HelloWork after the user's search` | B |
| B5 | `docs: manual searches only` | B |
| C1 | `feat(privacy): remove pause and reset learning` | C |
| C2 | `feat(frontend): redo Effacer mon activité` | C |
| C3 | `feat(privacy): remove Delete all` | C |
| C4 | `docs(adr): one privacy action left` | C |

**Owner decision (2026-12-06): "Three pushes A→B→C (Recommended)".** Each part is reviewed and pushed on its own.

- Push A fixes the blocker the issue describes.
- Push B carries the scheduler deletion: the largest test churn, about 60 tests deleted or rewritten.
- Push C is independent privacy work.

Push A and push B must not reference the issue with a closing keyword; they use `Refs #344`. The last
commit of push C carries `Closes #344`. Order: A, then B, then C. Each push starts from `origin/main`
with the previous push already landed, and runs `python scripts/compare_failures.py --run` before it is
pushed.

## Tests

Baseline before any change: `python -m pytest -q tests/test_collection_freeze.py
tests/test_settings_sources_api.py tests/test_privacy_learning.py tests/test_privacy_erasure.py
tests/test_privacy_delete_all.py tests/test_source_enablement.py tests/test_shipped_schedules.py
tests/test_collector_validation.py` gave **177 passed** (165 s).

Checks per commit:

- the targeted files named in each section;
- frontend `npm run lint`, `npx tsc -b`, `npm test`, `npm run i18n:check` (dead keys must be 0);
- per push, `python scripts/compare_failures.py --run`, which must print `OK: …`.

Known local noise: `tests/test_upgrade_config_migration.py` v1-fixture hash tests fail in every worktree under
`core.autocrlf=true`. This is not a regression.

Goldens: no scoring or pipeline golden is expected to change. Personalization changes only for an install
whose DB has `learning_paused=1`; test DBs default to 0. If `compare_failures` shows a golden diff, stop and
report it.

## Migration summary

| State | After this change |
|---|---|
| `settings.json` `collection_freeze`, `unofficial_sources*`, `background` | Left in place, never read. |
| `settings.json` `onboarding.step` | Clamped to the new maximum on read. |
| DB `app_state.learning_paused` | Ignored. |
| DB `app_state.learning_reset_at` | Still filters older signals (read-only; owner F2: "Keep honouring it"). |
| DB `schedule_definitions` / `schedule_executions` | Kept. Definitions are re-seeded with `startup_policy: disabled`, and nothing reads policies. |
| `source_breakers`, `erasure_jobs` | Unchanged. |
| HKCU Run value of this installation | Removed at the first tray launch. |
| `DELETE_ALL_PENDING.json` | Renamed to `.abandoned.json` once (paths, no content), with a warning and the lab markers lifted. Data it had not deleted stays (owner F4: "Log + document"). |
| `config/schedules.yaml` / `sources.yaml` edited by the user | Kept by the updater. Expert opt-out through `sources.yaml`. |

## Regression risks (overall)

- Unofficial sources start on upgraded installs, with a block risk. The breaker, the 429 cooldowns and
  Indeed's first-403 stop stay.
- No automatic retries or resumes. A paused or rate-limited HelloWork scan is resumed by hand; an
  interrupted one is continued by the next search's chain (B4).
- B4 chains the scan after the search, never during it (F1). Overlap is possible only when the user starts
  a second search during a scan, as already today; follow-up in #345 F1.
- An abandoned pending delete-all leaves its remaining data, with a log line only (owner-accepted, F4).
- The ranking changes for an install where learning was paused.
- Wizard indices: clamp tests cover them.
- Large test deletions: each deleted test is listed above, and none is skipped or xfailed.
- Overlap with #345 Dashboard/Onboarding hunks: a rebase is expected and the hunks are small.

## Acceptance criteria (issue)

- E1:
  - no Sources section;
  - every configured collector (FT API with credentials, FT web, Indeed, HelloWork through the scan that follows each search, Q12 refined) collects on a
    fresh and an upgraded install with no click;
  - no freeze notice and no Réactiver.
- E2: no model setting; the model downloads at start when it is missing.
- E3: no Apprentissage.
- E4: redone as above.
- E5: removed.
- Paramètres shows only Données and Effacer mon activité. The owner's Q9 removes the daily search time that
  the issue's acceptance criteria listed.
- No automatic search and no start with Windows.

## Out of scope / follow-ups (proposed issues)

1. The feedback hint "ne modifie pas encore votre classement" may be wrong now that personalization always
   runs: verify, then fix the text.
2. Tray "Pause scans / Resume scans" may be redundant with manual-only. Revisit with #345 F1.
3. A per-source health summary (replacing the deleted per-source view) belongs to #345 F1.

## Red Team verdict — round 1 (plan)

VERDICT: REQUEST_CHANGES · PLAN_SHA256: f0c0c5dbac3149533a6823cc9b85d2f45fd46016ca07cbb529d8ad7ce946dc4f · base 513c036

- F1 · high · B4 overlaps every manual search with the HelloWork scan; locked `insert_job` skips offers, locked `create_scan_run` fails the scan; chain the scan after the user's search instead (never after `after_scan` runs).
- F2 · medium · owner question: C1 keeps honouring `learning_reset_at` while Q4 says delete its semantics.
- F3 · medium · commit A2 deletes `app_settings` symbols still imported by `routes/sources.py` until A3 (commit not green).
- F4 · medium · abandoned pending delete-all: residual personal data, log-only signal; state it and get owner acknowledgement; `.abandoned.json` holds paths.
- F5 · low · `_known_sources` without the hellowork/indeed constant changes the sources.yaml opt-out behaviour; keep the constant or document.
- F6 · low · B2: call `Autostart.disable()` in `TrayApp.run()` guarded by `supported` and `try/except Exception`.
- F7 · low · A4/B3: write the onboarding step remap table.
- F8 · low · A4 change 5: drop the delete-all clause, give the reason for the erasure clause.
- F9 · low · A1 evidence points to a scratchpad script; inline it or point to the new test.
- F10 · low · B4: state that only the route starts scans (superseded by F1's rule if adopted).

## Dispositions — round 1

F1: accepted — fixed in Shared part (Q12 refined: "Scan after search"), B4 (rewritten: the scan is chained in `_dispatch` after the adopted user run with `start_scans_after`, never after `after_scan` runs; tests, risks, acceptance), B5 (ADR/README text), Regression risks (overall)
F2: accepted — fixed in Shared part (Q4 now quotes the owner's 2026-12-06 "Keep honouring it"), C1 (Required changes 3, Migration), C4 and Migration summary
F3: accepted — fixed in A2 (overview/choice routes deleted in A2 together with the `app_settings` symbols; tests moved) and A3 (backend part removed)
F4: accepted — fixed in Shared part (owner "Log + document" quoted), C3 (Proposed solution 2, Regression risks: residual data, `.abandoned.json` holds paths that may contain the Windows user name, no content), C4 (ADR 0037), Migration summary
F5: accepted — fixed in A2 (Required changes 2: kept constant `CONFIG_OPT_OUT_SOURCES = ("hellowork", "indeed")` in `_known_sources`; new test that a removed hellowork entry still hides its offers)
F6: accepted — fixed in B2 (Proposed solution: call in `TrayApp.run()` under `if self.autostart.supported:` inside `try/except Exception` with a log line; new test)
F7: accepted — fixed in A4 (Migration: step remap table for A4 and B3) and B3 (Migration points to it)
F8: accepted — fixed in A4 (Required changes 5: delete-all and erasure clauses dropped, with reasons)
F9: accepted — fixed in A1 (Evidence: script inlined with its output, and it points to `test_fresh_settings_file_collects_every_configured_source`)
F10: accepted — fixed in B4 (Proposed solution 3: the follow-up search is started only by the scheduler's after-scan hook with `trigger="after_scan"`, never through the route; the rule "an after_scan search never starts a scan" replaces it)

## Red Team verdict — round 2 (plan)

VERDICT: APPROVE · PLAN_SHA256: e7f71bfb5be9809f4f35b83ebd262077a6aae3bfdca8991fda99f8c84baef67f · base 513c036 · F1–F10 resolved

- F11 · low · B4 point 2: call `start_scans_with_search()` after `storage.close()` in the `finally` (implementer may follow this; either placement works).

Status: Approved for implementation (approved plan text = everything above this verdict block).
