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
- **Revision 2026-12-07** (pushes B and C only): push A landed (1ef7f8b, c7d4cbe, 8117781, b8a10f9, 5439e17)
  and #345 closed. Every file:line in B1–B5 and C1–C4 was re-checked against `origin/main` 23a2cbf
  (worktree `/home/user/fyj-wt/fyj-344`, Linux, `python`). Sections A1–A5 are history and were not
  re-checked.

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
- 2026-12-07 (chat), after push A and #345:
  - **Q13 paused HelloWork scan after #345 removed its card: "Resume it (Recommended)"**: "After each
    search, a paused HelloWork scan is resumed from where it stopped, like an interrupted one. Nobody can
    pause a scan from the app any more, so this only clears old pauses." B4 implements it: the chain no
    longer leaves a paused scan alone.

    What the code shows about "pause" today, so the reader knows what Q13 covers:
    - No page can pause or resume a scan: #345 F1b deleted the HelloWork card (b3535ed). The backend
      routes `POST /api/hellowork/pause` and `/resume` stay, with no UI caller.
    - The tray's "Pause scans" and the erase and data-cleanup actions still call `pause_all()`
      (`src/api/routes/scheduler.py:54-60`, `src/api/routes/privacy.py:95-99`,
      `src/api/routes/settings.py:213-216`). That sets the scheduler's in-memory `self._paused` and pauses
      a running scan at its next checkpoint; `resume_all()` resumes it. B4 keeps leaving scans alone while
      `self._paused` is set.
    - `self._paused` is not kept across a restart, but a paused checkpoint is. A scan paused by the tray,
      an erase or a cleanup, followed by a restart before "Resume scans", is therefore one of the "old
      pauses" Q13 clears.
  - **Red Team per push (Recommended)**: each push (B, then C) gets its own implementation Red Team loop
    before it is pushed. See "Commit split and pushes".
  - **Q14 the 1.x start-up task `FindYourJobWithAI_Backend`: "Remove it at first launch"**: "The tray app
    also deletes the old task once, like the registry entry. A complete \"no start with Windows\", but new
    Windows-only launcher code to write and test." B2 implements it.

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
  *2026-12-07:* #345 F1b deleted that card (b3535ed). On `origin/main` 23a2cbf the scan starts from
  `hellowork_daily` (`config/schedules.yaml:48-59`, `run_once_per_day` since A2) or from Paramètres ›
  Exécutions quotidiennes › "Lancer maintenant" (`DailyRunsCard`, `POST /api/scheduler/run/{id}`), which
  B3 deletes. `POST /api/hellowork/scan` stays, with no UI caller.
- When a scan completes, the scheduler already starts a pipeline run on its own
  (`src/scheduler/service.py:726-760`, `_start_pipeline_after_scan`).

With manual-only and no extra change, HelloWork offers would arrive only when the user presses the separate
HelloWork button. #345 F1 plans to remove that card ("one 'Lancer la recherche' button"); it did
(b3535ed, 2026-12-07).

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
  Start with Windows, the remaining wizard step, the HelloWork scan after the manual search (Q12 refined,
  Q13). **Commit order: B1 → B4 → B2 → B3 → B5** (ids unchanged). B4 comes right after B1 so that at every
  commit HelloWork can still be scanned: B1 removes the daily scan, and B3 removes the last UI trigger
  ("Lancer maintenant" in `DailyRunsCard`).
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
| `src/scheduler/service.py` | A1 (freeze hook), A2 (`opted_in`), B1 (automatic dispatch), B4 (the chain) | B4 is written on top of B1's `_dispatch`. |
| `src/launcher/tray.py`, `tests/test_launcher_tray.py` | B1 ("Pause scans" text), B2 (menu item, start-up removal: Run value and the 1.x task, Q14), B4 (the "paused" notification) | Separate hunks. |
| `tests/test_scheduler_pause_resume.py` | B1 (tick tests go, helpers move in), B4 (paused scan resumed by the chain) | |
| `tests/conftest.py`, `pyproject.toml` | A1 (freeze fixture and marker), A4 (no auto-download in tests) | |
| `README.md`, `docs/architecture.md` | A5, B5, C4 | |
| `docs/adr/0037-*.md` | created in A5, extended in B5 and C4 | |

### Interactions with other issues

- **#345 is closed (2026-12-07).** Status of each overlap on `origin/main` 23a2cbf:
  - **F1b (b3535ed, 3137d5f, 45c863c):** the Dashboard HelloWork card (Scan / Pause / Resume),
    `utils/scannerControl.ts`, the helpers `triggerHelloWorkScan` / pause / resume and the `ScanResumed`
    type are gone; the live run card moved to Recherches (`components/CurrentRunCard.tsx`). The backend
    `/api/hellowork/*` routes remain. The Today card still has the "Prochaine recherche" line, which B3
    removes. B4 chains the scan inside the scheduler, after the run that "Lancer la recherche" starts, so
    it needs no card.
  - **F3/F2 (45a6d9c, 2b8cda9):** the Qualité, Labo and `/design` pages and OpsAlerts are gone, and
    Compétences is merged. Nothing in B or C cites them. The erase lab checkbox that C2 drops is the last
    lab control in the UI.
  - **F6 (wizard):** after B3 the wizard is `welcome → profile → done`.
- **Another session's cleanup** (dd41f67, 818a22b, e14a12f, 259d78e, be017a2, a4710ca, 0688b0b): no file
  that B or C changes or cites was deleted. Two side effects:
  - 818a22b deleted this plan by mistake; it was restored from 846afbd (uncommitted until push B).
  - dd41f67 deleted `scripts/uninstall_startup.py`, which removed the 1.x Task Scheduler task
    `FindYourJobWithAI_Backend`. The remedy became `schtasks /Delete …` (`src/launcher/run.py:144`,
    `docs/windows-app.md:94-99`). Owner Q14: B2 now removes that task at the tray's start, and the
    command stays only as a fallback (B5).
- **#265** (whether a preflight-skipped source carries its stored offers): unaffected. The freeze skip reason
  disappears, and the other skip reasons stay.

### What stays (explicitly)

- The manual run: `POST /api/pipeline/run`, dashboard "Lancer la recherche".
- The HelloWork backend: the routes `/api/hellowork/{status,scan,pause,resume,scans}` (only `status` and
  `scans` have a UI caller, the scan history on Recherches, `pages/Pipeline.tsx:334-378`), its checkpoints
  and its 429 cooldown marker. The Dashboard card that offered Scan / Pause / Resume was removed by #345 F1b
  (b3535ed). A paused or interrupted scan is now continued by the scan that follows the next search (B4,
  Q13).
- `POST /api/scheduler/run/{definition_id}`: kept, with no UI caller once B3 deletes `DailyRunsCard`.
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
Line numbers re-checked on `origin/main` 23a2cbf (2026-12-07):
- `src/scheduler/service.py:1-62` (docstring), `:166-185` (`start` launches `_loop`).
- `:334-449` (`_loop`, `_tick`, `_scan_running`, `_check_and_dispatch`).
- `:501-587` (background, period, policy, retry).
- `:606-619`: `_dispatch` reads `interrupted_checkpoint_id` only to fill `_resumed_checkpoints` for `_tick`.
- `config/schedules.yaml:35-59` (`pipeline_daily` is `when_profile_saved`, `hellowork_daily` is
  `run_once_per_day` since A2).
- `src/api/app.py:223-246` (handlers, `background=` reader, `scheduler.start()`).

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
- `src/api/app.py:223-246`.
- `src/api/routes/scheduler.py` (docstrings).
- `src/app_settings.py:12-14` (docstring), `:99-111` (`BACKGROUND_DEFAULTS`, `parse_daily_time`),
  `:158-190` (`background_settings`, `update_background_settings`).
- `src/api/routes/settings.py:5-6` (docstring), `:26-31` (imports), `:68-90` (`/background`).
- `config/schedules.yaml`.
- `src/launcher/tray.py:174-175`.
- `README.md:59-60, 109-147` (B5).

### Required changes
1. `start()`: seed and recover only; no `_loop` thread.
2. Delete:
   - `_loop`, `_tick`, `_scan_running`, `_check_and_dispatch`, `_next_attempt`;
   - `_background*`, `_next_period_start`, `_completed_since`, `_period_start`, `_policy`;
   - `POLL_INTERVAL`, `MAX_RETRY_BACKOFF_SECONDS`, `COMPLETED_RUN_GRACE`;
   - `period_start`, `retry_backoff_seconds`;
   - the `background` and `tz` constructor parameters (`opted_in` already went in A2);
   - `_resumed_checkpoints` and its only writer, the checkpoint read at the top of `_dispatch`
     (`:606-619`);
   - `_terminal_logged` (used only by `_next_attempt`);
   - the imports that become unused: `BACKGROUND_DEFAULTS`, `parse_daily_time`, `local_config_path`
     (the `when_profile_saved` branch of `_policy`), and whatever else `ruff check` then reports as
     unused (`time`, `tzinfo`, `Mapping` are expected).
3. Failed-attempt numbering in `trigger_manual` and `adopt_pipeline_run` uses `_utc_day_start(now)`.
4. Rewrite the module docstring: manual dispatch only.
5. `get_status()` returns `{"schedules": [{id, source_id, label, enabled, startup_policy, is_running,
   last_execution}], "paused": bool}`. The route `GET /api/scheduler/status` (`src/api/routes/scheduler.py:22-34`)
   still adds `source_breakers` (`breaker_rows`, kept by A2), so the response stays
   `{schedules, paused, source_breakers}` (F19; `tests/test_source_breaker.py:345` reads it, unchanged).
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
Test counts and names re-checked on 23a2cbf (2026-12-07).
- Delete:
  - `tests/test_scheduler_retry_policy.py` (12), `tests/test_scheduler_local_time.py` (12);
  - `tests/test_scheduler_pipeline_daily.py` (17) as a file. Its tests are sorted (F14):
    - **move unchanged** to `tests/test_scheduler_service.py`, with `_Clock`, `_Handler`, `_IdleRunner`,
      `_defs`, `_service`, `_executions`, `_WaitingHandler` and `_Runner`: the four `PipelineHandler` tests
      `test_handler_reports_the_run_outcome` (`:360`, parametrized), `test_a_run_that_reached_no_source_is_not_the_days_run`
      (`:368`), `test_handler_reports_interrupted_on_shutdown` (`:381`),
      `test_handler_skips_when_a_run_is_already_in_progress` (`:393`), and
      `test_a_manual_run_is_not_recorded_without_a_pipeline_schedule` (`:306`);
    - **move and adapt**: start the run with `svc.trigger_manual("scan_daily")` (or
      `trigger_manual("pipeline_daily")` for `:252`, which has no scan) instead of `_tick`, and drop the "no
      second run on a later tick" lines. This applies to `test_a_completed_scan_starts_the_pipeline_through_its_schedule`
      (`:210`), `test_a_failed_pipeline_start_leaves_the_scan_completed` (`:228`),
      `test_without_a_pipeline_schedule_a_scan_still_starts_the_runner` (`:244`),
      `test_a_pipeline_run_does_not_start_another` (`:252`) and `test_a_completed_manual_run_counts_for_the_day`
      (`:280`; only its trailing `_tick` part goes, so it checks that the adopted run is recorded);
    - **delete** (automatic dispatch only): `:129` `test_nothing_runs_on_the_example_profile`, `:138`
      `test_runs_once_per_day_once_the_profile_is_saved`, `:156` `test_days_missed_while_closed_give_one_catch_up_run`,
      `:180` `test_waits_while_a_scan_is_running`, `:196` `test_waits_for_a_scan_dispatched_in_the_same_tick`,
      `:294` `test_a_failed_manual_run_does_not_count` (retry timing) and `:404`
      `test_shipped_pipeline_daily_runs_once_the_profile_is_saved`;
  - in `tests/test_shipped_schedules.py` (3): `test_only_the_hellowork_scan_runs_without_a_saved_profile`
    and `test_startup_and_rollover_ticks_scan_hellowork_once` (A2's new name for
    `test_a_chosen_source_scans_once_a_day`); keep `test_manual_trigger_still_dispatches`, and **add**
    `test_both_shipped_schedules_are_manual_only`: the shipped yaml's two entries have `startup_policy:
    disabled` and `enabled: true` (F14);
  - in `tests/test_scan_rate_limit.py` (9): `test_scheduler_waits_out_the_cooldown_and_counts_no_failure`
    (`:150`, drives `_tick`; B4's chain tests cover the cooldown) and
    `test_a_former_when_opted_in_schedule_runs_without_a_choice` (`:182`, no policies are read).
- `tests/test_scheduler_service.py` (49). `TestSchedulerStorage`, `TestSchedulerStorageExecutions`,
  `TestTryReserveExecution`, `TestStaleRecovery` (`:69-425`), `TestConcurrentReservation` (`:760`) and
  `TestHelloWorkHandler` (`:840`) stay unchanged. In `:444-1083` (F14):
  - `TestSchedulerService` (`:444`):
    - delete `test_startup_triggers_dispatch_when_no_prior_run` (`:470`),
      `test_startup_skips_dispatch_when_completed_today` (`:482`),
      `test_startup_triggers_when_last_run_was_yesterday` (`:516`) and
      `test_startup_triggers_when_offline_multiple_days` (`:550`);
    - adapt, calling `svc.trigger_manual("test_daily")` after `svc.start()` in place of waiting for the
      startup dispatch: `test_disabled_schedule_never_dispatches` (`:585`; `start()` dispatches nothing and
      `trigger_manual` raises `ValueError`), `test_handler_already_running_blocks_dispatch` (`:596`;
      `RuntimeError`), `test_no_handler_registered_does_not_crash` (`:608`; `ValueError`, no execution),
      `test_dispatch_records_completion` (`:621`) and `test_dispatch_records_failure` (`:641`);
  - `TestManualTrigger` (`:674`): keep. In `test_manual_trigger_runs_even_when_completed_today` (`:714`) the
    "startup tick should skip" comment becomes "start() dispatches nothing"; the assertions are unchanged.
  - `TestTriggerValues::test_startup_trigger_stored` (`:807`): replace with `test_manual_trigger_stored`
    (`start()` stores no execution; `trigger_manual` stores `trigger == "manual"`).
  - `TestAutoPipelineTrigger` (`:916`): all six tests keep their assertions. Each replaces
    `svc.start(); time.sleep(0.8)` with `svc.start(); svc.trigger_manual("hw_daily");
    svc.join_dispatches(timeout=5)`.
  - `test_a_stored_linkedin_schedule_is_kept_never_dispatched_and_not_listed` (`:1083`): `_tick` becomes
    `svc.trigger_manual("hw_daily")`, plus `trigger_manual("linkedin_daily")` raises `ValueError` (no
    handler); its other assertions stay.
- `tests/test_scheduler_pause_resume.py` (15). It imports `_DAY, _Clock, _executions, _service, _statuses,
  _tick` from `test_scheduler_retry_policy.py`, which is deleted, so:
  - move `_DAY`, `_Clock`, `_executions`, `_service` and `_statuses` into the file, with the constructor
    adapted (no `background`, no `tz`); drop `_tick`;
  - delete the tests that check automatic dispatch only: `test_paused_source_is_skipped_without_an_execution_row`
    (`:58`), `test_interrupted_checkpoint_is_resumed_even_when_today_is_completed` (`:111`),
    `test_failed_checkpoint_is_not_auto_resumed_after_completion` (`:130`),
    `test_interrupted_checkpoint_is_resumed_on_a_retry_exhausted_day` (`:178`),
    `test_an_interrupted_checkpoint_is_auto_resumed_once_not_every_tick` (`:206`),
    `test_manual_resume_of_an_unchanged_checkpoint_is_not_redispatched` (`:230`) and
    `test_checkpoint_read_error_at_dispatch_does_not_strand_the_execution` (`:250`; the read it covers goes
    with `_resumed_checkpoints`);
  - adapt, driving the run with `trigger_manual` or `resume_source` instead of `_tick` and dropping the
    "no dispatch on later ticks" assertions: `test_paused_run_is_interrupted_not_failed_and_not_retried_until_resumed`
    (`:72`), `test_mock_handlers_are_never_read_as_paused` (`:141`),
    `test_pause_all_stops_dispatching_and_pauses_running_scans_until_resumed` (`:287`) and
    `test_resume_all_leaves_a_source_the_user_had_paused_on_its_own` (`:307`; `resume_all` still leaves it,
    and B4 adds the test that the chain resumes it);
  - keep unchanged: `:96`, `:102`, `:152` (`test_handlers_report_a_pause_stop`), `:320`
    (`test_scheduler_pause_routes`).
- `tests/test_crash_resume.py::test_a_scan_killed_mid_run_resumes_from_its_checkpoint_without_duplicates`
  relies on automatic dispatch in three places (F13):
  - the agent script (`AGENT`, `:77`) calls `.trigger_manual("hellowork_daily")` (the id in `SCHEDULES`,
    `:25-31`) after `.start()`, since `start()` no longer dispatches;
  - the parent calls `scheduler.resume_source("hellowork")` after `scheduler.start()`, and the five-tick loop
    (`:146-148`) goes;
  - the expected executions become `[("interrupted", "manual"), ("completed", "resume")]` (`:171-173`).

  The "machine was off for three days" comment (`:106-107`) and the "ONE catch-up run" comment are reworded:
  nothing catches up on its own; resuming continues the killed scan once. The no-duplicate and
  same-logical-scan assertions stay.
- `tests/test_onboarding_api.py::test_other_settings_are_kept` (`:75-78`) uses PUT/GET
  `/api/settings/background`, which B1 deletes (F12). Rewrite it: write `{"background": {"daily_time":
  "09:30"}}` into the test's `settings.json` by hand, PUT `{"step": 2}` to `/api/settings/onboarding`, then
  read the file and assert `background.daily_time` is still `"09:30"`.
- `tests/test_settings_sources_api.py::test_status_says_when_the_next_run_is` (`:102`): delete it. The file
  keeps `test_sources_overview_and_choice_routes_are_gone` (from A2).
- `tests/test_app_settings.py` (5): drop the background tests.
- `tests/test_launcher_tray.py`: the "Pause scans" notification text.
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
- Executions found `running` at start become `interrupted`, as today. The HelloWork card that offered
  Resume is gone (#345 F1b); the scan that B4 chains after the next search continues the checkpoint.
- The reviewer asked two questions, answered here:
  - The 2.x shipped `schedules.yaml` already counts as "edited" for the config migration, because
    `KNOWN_RELEASED_DEFAULTS` (`src/upgrade/config_migration.py:44-46`) holds only v1.0.0 hashes. The
    updater therefore keeps an installed 2.x file rather than replacing it. That is harmless after B1,
    because no code reads `startup_policy` any more, and the ids are unchanged.
  - `startup_policy: disabled` does not block manual triggers. `trigger_manual` checks only `enabled`
    (`src/scheduler/service.py:328-329`), which stays `true`.

### Regression risks
- An interrupted, paused or rate-limited HelloWork scan no longer resumes on its own timer. There is no
  Resume button any more (#345 F1b deleted the card and `scannerControl`). B4, the next commit, makes the
  scan that follows each search continue it (a rate-limited one once its cooldown has passed).
- A failed search is no longer retried. The user clicks again.

### Acceptance criteria
Leaving the app open for days starts no search and no scan.

### Out of scope / follow-ups
Notification categories that assumed background runs ("source_paused") still fire for manual runs; no change.

## B2 — No start with Windows; remove an existing entry at the next launch

### Problem statement
Owner Q9: the app must not start with Windows, and an existing entry is removed. Owner Q14 (2026-12-07):
the 1.x Task Scheduler task `FindYourJobWithAI_Backend` is removed too, at the tray's first launch.

### Evidence (commands + output)
- `src/launcher/autostart.py` (HKCU Run value `FindYourJobWithAI`).
- The 1.x task: `git show dd41f67^:scripts/uninstall_startup.py` (deleted by dd41f67). It ran
  `["schtasks", "/Delete", "/TN", "FindYourJobWithAI_Backend", "/F"]` and, when that failed, told "absent"
  from "real error" with `schtasks /Query /TN FindYourJobWithAI_Backend` (non-zero = absent, which works in
  any Windows language). Its docstring and `git show dd41f67^:scripts/Start_backend.bat` ("Used by Windows
  Task Scheduler") show the task ran a 1.x **source checkout's** `scripts\Start_backend.bat`.
  `scripts/install_startup.py`, which created it, is not in this shallow clone's history, so the task's exact
  action string could not be read. The launcher still mentions the task (`src/launcher/run.py:98, 143-144`).
- Tray menu "Start with Windows" (`src/launcher/tray.py:204-208, 236-237`).
- CLI `autostart on|off` (`src/launcher/__main__.py:14, 51, 92-110`).
- `GET/PUT /api/settings/autostart` (`src/api/routes/settings.py:120-157`; docstring `:9-10`, import `:37`).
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
- **The 1.x task (Q14).** New module `src/launcher/legacy_task.py` (about 40 lines):
  - `TASK_NAME = "FindYourJobWithAI_Backend"`.
  - `class LegacyStartupTask`, with `__init__(self, run: Callable[[list[str]], subprocess.CompletedProcess]
    | None = None, platform: str | None = None)`. The default `run` is `subprocess.run(args,
    capture_output=True, text=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))`:
    the tray runs under `pythonw`, and without that flag each `schtasks` call would flash a console
    window. The default `platform` is `sys.platform`. Both are injectable, so the tests run on Linux.
  - `supported`: `platform == "win32"`. Unlike `Autostart.supported` it does not require the installed
    runtime: a 1.x user may start 2.x from a source checkout too.
  - `remove() -> tuple[bool, str]`:
    1. run `["schtasks", "/Query", "/TN", TASK_NAME]`. A non-zero code means the task is absent: return
       `(False, <its stdout+stderr, stripped, at most 200 characters>)`. This is idempotent and not an
       error;
    2. otherwise run `["schtasks", "/Delete", "/TN", TASK_NAME, "/F"]` and return `(True, "")` on 0;
    3. a non-zero delete code raises `RuntimeError` carrying schtasks' output.
  - The name is passed as one exact argument; no wildcard, folder or pattern is ever used, so no other task
    can match.
- `TrayApp.__init__` takes `legacy_task: LegacyStartupTask | None = None`. **The default is None, meaning
  nothing is removed.** Only `src/launcher/__main__.py:88` passes `LegacyStartupTask()`. So the existing
  tray tests, which build `TrayApp` themselves, can never run the real `schtasks` on a developer's Windows
  machine.
- **Off the UI thread (F20).** `/Query` plus `/Delete` can take up to 2 × 15 s when `schtasks` hangs. So
  the removal runs in its own daemon thread, `TrayApp._remove_legacy_task`, named `tray-legacy-task`.
  `TrayApp.run()` starts it right after the Run-value removal, before `icon.run()`, and keeps it as
  `self.legacy_thread` so tests can join it. The icon, the menu and the launcher's backend start never wait
  for it, and Quit does not wait for it either (daemon). This costs a few lines. Running it inline would
  delay the icon by up to 30 s in the worst case.
- `_remove_legacy_task()` does nothing unless `self.legacy_task is not None and self.legacy_task.supported`
  and the marker below is absent. It runs inside `try/except Exception`:
  - when `remove()` returns `(True, _)`, log "Removed the old 1.x start-up task FindYourJobWithAI_Backend."
    through `self.launcher.out`, then write the marker;
  - when the task is absent (`(False, output)`), log one plain line, "Old 1.x start-up task not found
    (schtasks /Query: <output>).", then write the marker. `launcher.log` has no levels, so a plain line is
    its INFO;
  - on any exception (`FileNotFoundError` when `schtasks` is missing, `subprocess.TimeoutExpired`, the
    `RuntimeError` above, an access error), log "Could not remove the old start-up task
    FindYourJobWithAI_Backend: <reason>. Remove it with schtasks /Delete /TN FindYourJobWithAI_Backend /F."
    Write **no** marker, so the next launch tries again. The tray always starts.
- **Once: a marker in `logs/`, like the tray's first-run hint.** The 2026-12-07 revision said "every launch,
  no marker" because the launcher writes no state. That was wrong: the tray already records
  `HINT_MARKER = ".tray-hint-shown"` in `self.launcher.s.logs_dir` (`src/launcher/tray.py:37, 262-269`),
  and that is not `data/` or config. So B2 writes `LEGACY_TASK_MARKER = ".legacy-task-checked"` in the same
  folder, the same way (`touch`, `OSError` ignored), once the outcome is final (removed, or absent). Later
  launches skip `schtasks` entirely, and the `/Query` output is logged once. Deleting `logs/` only makes
  the next launch check again, which is harmless. A task re-created after the marker by a 1.x
  `install_startup.py` would not be removed. That script no longer exists in 2.x, and the documented
  fallback command covers it (B5).
- **Exact name only, no check that the task points to this installation.** This is unlike `Autostart`,
  which removes only its own value, for three reasons:
  - the 1.x task ran a source checkout's `scripts\Start_backend.bat` (Evidence), while 2.x runs from the
    installed `{app}` folder or another checkout. A "points to this installation" check would therefore
    almost never match, and Q14 would do nothing;
  - the name belongs to this product, and no 2.x version creates it. Any task by that name is a 1.x
    leftover of this app, never another program's;
  - only one such task can exist per user (Task Scheduler names are unique), whereas several 2.x copies can
    each own a Run value. That is why `Autostart` compares the command and this check does not need to.

  Reading the action would also need `schtasks /Query /XML` and parsing it, more Windows-only code for no
  practical gain.

### Files/components affected
- `src/launcher/autostart.py`: drop `enable`, keep `enabled`/`disable`/`supported`, update the docstring.
- `src/launcher/legacy_task.py` (new, Q14).
- `src/launcher/tray.py`:
  - the `legacy_task` parameter, `LEGACY_TASK_MARKER`, `_remove_legacy_task` and its thread in `run()`;
  - delete `toggle_autostart` (`:204-208`) and the menu item (`:236-237`);
  - module docstring `:10-11`.
- `src/launcher/__main__.py:88` (passes `LegacyStartupTask()`).
- `src/launcher/__main__.py`: `autostart` accepts only `off`, kept for the uninstaller.
- `src/api/routes/settings.py`.
- `packaging/windows/FindYourJob.iss` (unchanged, still `autostart off`).
- Frontend `AutostartSwitch.tsx` is deleted in B3.

### Required changes
As above. The tray menu loses the item. Log "Start with Windows removed" when a value was removed.

### Tests to add or modify
- `tests/test_launcher_tray.py:38-85` (the plan said `tests/test_launcher.py`; the autostart tests have
  always lived in `test_launcher_tray.py`): keep `test_autostart_command_starts_the_tray_without_a_window`,
  `test_autostart_never_removes_another_installations_value` and
  `test_autostart_refused_outside_the_installed_app` (its `on` call becomes `off`); delete
  `test_autostart_on_off_round_trip`; `test_autostart_cli` keeps only `off`.
- **New, fails before:**
  - `test_tray_start_removes_this_installations_start_up_entry`, using the injectable read/delete;
  - `test_tray_start_survives_a_failing_or_unsupported_autostart`: `supported` False means no call, and a
    `delete` that raises `ModuleNotFoundError` is logged and the tray still starts.
- **New, Q14**, in `tests/test_launcher_tray.py`, with a fake `run` that records its argument lists and
  returns `subprocess.CompletedProcess` objects, and `platform="win32"` unless stated:
  Each test joins `app.legacy_thread` before asserting.
  - `test_first_launch_removes_the_1x_startup_task`: `/Query` returns 0; the tray calls exactly
    `["schtasks", "/Query", "/TN", "FindYourJobWithAI_Backend"]`, then
    `["schtasks", "/Delete", "/TN", "FindYourJobWithAI_Backend", "/F"]`, logs the removal, writes the
    marker, and starts. Fails before (no module).
  - `test_an_absent_1x_task_is_not_an_error`: `/Query` returns 1 with some output; no `/Delete` call; the
    "not found" line with that output is logged once and the marker is written; a second launch calls `run`
    zero times (once only).
  - `test_a_failing_schtasks_is_logged_and_the_tray_still_starts`, parametrized over three failures: `/Delete`
    returns 1, `run` raises `FileNotFoundError`, and `run` raises `subprocess.TimeoutExpired`. Each time the
    "Could not remove" line is logged, no marker is written, and the tray starts.
  - `test_a_slow_schtasks_does_not_delay_the_tray`: `run` blocks on an Event; the icon becomes visible and
    the launcher's `run` is called before the Event is set.
  - `test_nothing_is_called_off_windows`: with `platform="linux"`, `run` is never called.
  - `test_the_tray_removes_no_task_unless_given_one`: a `TrayApp` built without `legacy_task` (the
    existing tests' form) never calls `run`, even on `win32`.
- `tests/test_launcher_tray.py::test_tray_quit_stops_the_launcher_and_the_icon` (`:265`; its toggle at
  `:279-282`): drop the toggle lines, and assert instead that no menu item is called "Start with Windows"
  (F20). `TrayApp.toggle_autostart` is deleted.
- `tests/test_settings_autostart_api.py`: delete (7), plus a new 404 assertion.

### Migration / compatibility
At the first launch of the new version, an existing entry for this installation is removed. Another copy's
value is left alone.

At the first tray launch on Windows (Q14), the 1.x task `FindYourJobWithAI_Backend` is deleted if it exists.
The 1.x checkout itself, and its `scripts\Start_backend.bat`, are not touched and can still be run by hand.
Once the task is removed or found absent, `logs/.legacy-task-checked` is written and later launches skip
the check. The uninstaller is unchanged.

### Regression risks
- A user who relied on sign-in start must open the app by hand. That is the owner's decision.
- Q14: a user who still runs a 1.x checkout on purpose and relies on its logon task loses that start. This
  follows from the owner's choice and is the reason the name is matched exactly.
- `schtasks` could hang or be slow. Each call has a 15 s timeout, and the work runs on its own thread, so
  the icon and the backend never wait for it. A failure is logged, never fatal, and retried at the next
  launch.
- If the user lacks the right to delete the task (one created elevated), `/Delete` fails. That is logged with
  the manual command, and the tray starts.

### Acceptance criteria
- After one tray launch, HKCU Run holds no value for this installation (checked with the injected registry
  functions).
- After one tray launch on Windows, the task `FindYourJobWithAI_Backend` no longer exists. The injected
  runner proves the exact commands; a manual check on Windows (`schtasks /Query /TN
  FindYourJobWithAI_Backend` fails after a launch) is listed as not testable in CI.
- An absent task or a failing `schtasks` never stops the tray, and nothing is run off Windows.

### Out of scope / follow-ups
- The uninstaller (`FindYourJob.iss`) does not delete the 1.x task: the tray has done it by then.
- The launcher messages that mention the task (`src/launcher/run.py:98, 143-144`) stay. They still describe
  a backend started outside the launcher, and they are the fallback if the removal failed.

## B3 — Frontend: Paramètres without background cards; wizard without the daily step; no "next run"

### Problem statement
- `BackgroundCard` (on/off, daily time, autostart) and `DailyRunsCard` describe runs that no longer exist.
- The wizard's "Recherche quotidienne" step and its done text promise a daily search, and so do the Today
  card's "Prochaine recherche" and the first-run "Bien démarrer" card.

### Evidence (commands + output)
Re-checked on 23a2cbf (2026-12-07), paths under `frontend/src/`:
- `pages/Settings.tsx:2, 14-15`.
- `components/settings/{BackgroundCard,DailyRunsCard,AutostartSwitch}.tsx`, and
  `components/settings/__tests__/AutostartSwitch.test.tsx`.
- `pages/Onboarding.tsx:9, 15, 143`.
- `onboarding.done.body` (`translation.json:113`): "L’application cherche désormais d’elle-même une fois
  par jour…".
- `components/TodayCard.tsx:4, 19, 23, 50` (`dashboard.today.nextRun`). #345 F1a/F1b kept this line.
- `components/GettingStarted.tsx:19, 26-30` (on the Dashboard before the first search,
  `pages/Dashboard.tsx:109`):
  - `components.gettingStarted.intro` (`translation.json:227`): "Une fois votre profil enregistré,
    l’application cherche d’elle-même une fois par jour. D’ici là, elle ne collecte rien.";
  - `components.gettingStarted.sources` (`:229`) says the unofficial sources "restent désactivées sauf si
    vous les choisissez ou cliquez sur <b>Lancer la collecte</b> sur leurs cartes ci-dessous". That has been
    wrong since A2 (always on) and #345 F1b (no cards). A3 missed it, so B3 fixes it with the rest of the
    card.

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
   `getBackgroundSettings`/`updateBackgroundSettings`, the autostart helpers, `runScheduleNow` (its only
   caller is `DailyRunsCard`), and their query keys (`BACKGROUND_QUERY_KEY`, `AUTOSTART_QUERY_KEY`,
   `SCHEDULER_QUERY_KEY`). `getHelloWorkStatus` and `listHelloWorkScans` stay: Recherches uses them
   (`pages/Pipeline.tsx:3, 340, 345`).
6. Delete the `settings.background.*`, `settings.runs.*`, `dashboard.today.nextRun` and
   `onboarding.steps.background` keys.
7. "Bien démarrer" card (`GettingStarted`):
   - `components.gettingStarted.intro`: "Rien ne démarre seul : lancez la recherche quand vous le
     souhaitez, une fois votre profil enregistré.";
   - `components.gettingStarted.sources`: "Sources sans compte : {noAccount} et {scanners}. {scanners} est
     parcourue juste après chaque recherche ; ses offres arrivent environ 30 minutes plus tard." (true once
     B4 has landed, which is why B4 comes before B3; `noAccount` and `scanners` keep their values). The
     wording must pass `i18n/__tests__/frenchWording.test.ts` (no "scan", "pipeline", …).

### Files/components affected
- `frontend/src/pages/{Settings,Onboarding}.tsx`, `components/TodayCard.tsx`, `components/GettingStarted.tsx`
  (text only, through its keys).
- `components/settings/*` (as listed), `components/settings/index.ts`, `components/settings/queryKeys.ts`.
- `api/sources.ts:51-113`.
- `test/axe.test.tsx:22-23`.
- `locales`.
- `src/app_settings.py:53-56` (`ONBOARDING_MAX_STEP` and its comment).

### Required changes
As above. Settings subtitle: "Vos données sur cet ordinateur."

### Tests to add or modify
- `pages/__tests__/Settings.test.tsx:88-131` (the four background/daily-run tests in
  `describe('Settings › Sources and background')`: `turns background collection off`, `saves the daily
  time`, `shows each daily run in plain words and starts one now`, `says nothing runs daily while
  background collection is off`): delete; drop the `GET /scheduler/status` and
  `POST /scheduler/run/pipeline_daily` routes from its fixture (`:38-71`); rename the `describe` to
  `'Settings'`.
- `components/settings/__tests__/AutostartSwitch.test.tsx`: delete.
- `components/__tests__/TodayCard.test.tsx`: drop the `getSchedulerStatus` mock (`:10-30`); **new:** there is
  no next-run line even when the API would offer one.
- `components/__tests__/GettingStarted.test.tsx:11-13` (`says the daily search waits for a saved profile`):
  rewrite as `it('promises no automatic search')`, asserting the new intro and that no text matches
  `/quotidien|chaque jour|d’elle-même|désactivées/`. Fails before.
- `pages/__tests__/Onboarding.test.tsx:84` (`shows four steps, without Sources and Rapprochement`): three
  steps; `the last step can start the first search` (`:155`) stays.
- `tests/test_onboarding_api.py`: maximum 2. `test_the_step_survives_a_restart` (`:35-50`) stores step 3,
  which becomes invalid: use 2. The clamp test (`:53`) adds the A4-era steps 2 and 3 → 2.
- **New, fails before:** `it('Paramètres shows only Données and Effacer mon activité')`. It asserts the card
  headings, so it fails before C1–C3 too; it is written in B3 against the then-current set and tightened in C3.

### Migration / compatibility
Stored step 2 or more reads as 2 ("done"). See the remap table in A4 (F7).

### Regression risks
None beyond B1.

### Acceptance criteria
No text mentions a daily or automatic search (`grep -i "quotidien\|chaque jour\|d’elle-même" locales`
finds none in the remaining keys; `settings.runs.*` goes whole, so its `interruptedHelp` "reprendra
d'elle-même" goes too).

### Out of scope / follow-ups
None.

## B4 — One click: the user's search, then the HelloWork scan, then a follow-up search (Q12 refined)

### Problem statement
- Without a schedule, nothing in the UI would start a HelloWork scan: #345 F1b deleted the Dashboard card
  (b3535ed), and B3 deletes the last trigger, "Lancer maintenant" in `DailyRunsCard`. HelloWork would then
  never be collected.
- A paused HelloWork scan has no Resume button any more (same commit of #345). Owner, 2026-12-07 (Q13):
  **"Resume it (Recommended)"**: after each search, a paused scan is resumed from where it stopped, like an
  interrupted one.
- Owner, 2026-12-06: **"Scan after search (Recommended)"**. With one click, the user's search runs. When it
  ends, whatever its outcome, the HelloWork scan starts. When the scan ends, the existing after-scan hook
  starts the follow-up search.

This replaces the first answer, "Search + background scan". The Red Team (F1) showed that running the scan
during the search makes them compete for `jobs.db`.

### Evidence (commands + output)
Line numbers re-checked on `origin/main` 23a2cbf (2026-12-07). They are **before B1**; B1 shortens
`service.py`, so the implementer finds the same code by name.
- `config/sources.yaml:101-121`: HelloWork is `active: false`, decoupled from the pipeline.
- `src/api/staged_sources.py:78-130` and `src/pipeline/orchestrator.py:622-641`: the pipeline only snapshots
  staged offers.
- `src/api/routes/pipeline.py:63-92`: `POST /api/pipeline/run` calls `runner.start_run` (`:81`), then
  `scheduler.adopt_pipeline_run(run_id)` (`:88`) inside a `try/except Exception`.
- `src/scheduler/service.py`:
  - `:451-480`: `adopt_pipeline_run` reserves a `trigger="manual"` execution and dispatches it with
    `work=lambda: wait(run_id)`, so the dispatch thread ends exactly when the user's run ends;
  - `:589-756`: `_dispatch` / `run()` record the outcome;
  - `:698-735`: after a *scan* completes, the after-scan hook starts the pipeline through
    `_start_pipeline_after_scan` (`:482-499`) → `trigger_manual(defn.id, trigger="after_scan")`, when no
    other handler is busy and no pipeline run is in progress;
  - `:278-298`: `resume_source` is only `trigger_manual(defn.id, trigger="resume")`;
  - `:197-225`: `pause_all` sets `self._paused` and asks a running scan to pause; `resume_all` clears it
    and resumes only the scans `pause_all` paused (`_paused_by_pause_all`).
- Concurrency evidence that rules out an overlap:
  - `src/scheduler/service.py:698-705` (sustained "database is locked");
  - `src/hellowork/scanner.py:335-345`: a locked `insert_job` skips the offer;
  - `src/hellowork/scanner.py:260-283`: a locked `create_scan_run` fails the scan.
- `src/scheduler/handlers.py:76-84, 104-128`: `_scanner_dispatch` calls `scanner.run_scan()`. The handler
  exposes `is_running`, `is_paused`, `interrupted_checkpoint_id` and `rate_limited_until`.
- **How a paused checkpoint is resumed (Q13).** `run_scan()` continues a paused checkpoint by itself; no
  separate resume code exists or is needed:
  - `POST /api/hellowork/resume` (`src/api/routes/hellowork.py:144-161`) → `scan_control.resume_scan`
    (`src/scan_control.py:458-478`) → `scheduler.resume_source("hellowork")` → `trigger_manual(...,
    trigger="resume")` → `HelloWorkHandler.dispatch()` → `scanner.run_scan()`. That is the same path the
    chain takes with `trigger="with_search"`.
  - `run_scan()` → `_next_scan_id()` (`src/hellowork/scanner.py:190-200`) → `resumable_scan_id`
    (`src/scan_control.py:189-213`), which accepts a checkpoint labelled `interrupted`, `paused`,
    `rate_limited` or unlabelled, so the paused scan's history row is reopened. `_do_scan`
    (`scanner.py:285-320`) then relabels the checkpoint `running` and skips its completed slugs, whatever
    its label.
  - Existing tests already show it:
    `python -m pytest -q tests/test_hellowork_scanner.py -k "test_resume_skips_completed_slugs_and_completes or test_pause_survives_restart"`
    → `2 passed, 34 deselected` (2026-12-07). Both pause a scan, then call `run_scan()` again (the second one
    after a simulated restart), and only the remaining slugs are fetched.
  - Only the scheduler's old automatic path refused a paused scan: `_check_and_dispatch`
    (`service.py:382-386`), which B1 deletes. `interrupted_checkpoint_id` returns None for a paused
    checkpoint (`src/scan_control.py:288-309`), so a paused scan was never auto-resumed before.

### Root cause
HelloWork's ~30-minute scan is decoupled from the pipeline by design, and B1 removes the schedule that
started it.

### Classification & severity
Behaviour, P2. No contract change: the `POST /api/pipeline/run` request and response are unchanged.

### Proposed solution
1. **New method `SchedulerService.start_scans_with_search() -> dict[str, str]`.** It loops over every
   handler except `pipeline` (today only `hellowork`) and returns, per source, the execution id or why it was
   left alone. A source is left alone when:
   - the scheduler is paused (`self._paused`): the tray's "Pause scans", or an erase or data cleanup in
     progress (both call `pause_all()` before they rewrite the database, `src/api/routes/privacy.py:95-99`,
     `src/api/routes/settings.py:213-216`). This one guards the database, so it stays;
   - the handler is running (this includes a scan that is pausing);
   - its `rate_limited_until` marker is in the future (an ISO time; a past or unparsable marker does not
     block);
   - it has no enabled schedule definition.

   **A paused scan is not left alone (owner Q13, 2026-12-07).** The method does not read `is_paused`.
   `trigger_manual` dispatches it, and `run_scan()` continues the paused checkpoint from where it stopped,
   exactly as `POST /api/hellowork/resume` does (see Evidence). An interrupted checkpoint, and a
   rate-limited one whose cooldown has passed, are continued the same way.

   Otherwise it calls `trigger_manual(defn.id, trigger="with_search")`. It catches `RuntimeError` and
   `ValueError` and never raises.

   The returned reason strings are `"scheduler_paused"`, `"running"`, `"rate_limited_until <iso>"` and
   `"no_schedule"`; they are logged at INFO, never shown in the UI.
2. **Chain it after the user's search, inside the scheduler.**
   - `_dispatch` gets a keyword parameter `start_scans_after: bool = False`. Only `adopt_pipeline_run`
     passes `True`.
   - In `run()`, after the outcome is recorded (completed, failed, interrupted, or an exception, so in the
     `finally` after `storage.close()` or right before it), call `self.start_scans_with_search()` when
     `start_scans_after` is set and `self._stop_event` is not set (no scan is started during shutdown).
     Wrap it in try/except with logging.
   - "Whatever its outcome" follows the owner's wording: a failed search still lets HelloWork be collected.
   - **Race with `pause_all()` (F23).** Without care, the chain could read `self._paused` as clear, then
     `pause_all()` (an erase or cleanup starting at that instant) could find no running scan to pause, and
     the chain would start the scan anyway. Two cheap measures:
     - a `threading.Lock`, `self._chain_lock`, held by `pause_all()` around setting `_paused` and asking the
       running scans to pause, and by `start_scans_with_search()` around its checks and `trigger_manual`;
     - in the dispatch thread, a `with_search` execution takes the same lock and re-checks `_paused` just
       before `handler.dispatch()`. If it is set, the execution is recorded `skipped` ("scheduler paused")
       and nothing runs.

     The lock cannot close the window completely, which is why the residual risk is recorded below. A scan
     reports `is_running()` only once `run_scan()` has set its scan id inside the dispatch thread, after the
     lock is released, and `run_scan()` clears any earlier pause request when it starts
     (`src/hellowork/scanner.py:202-217`). What is left is the few milliseconds between that re-check and
     `run_scan()` taking its scan id.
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
6. **Texts and comments that still say a paused scan waits for the user (Q13), or that promise a timed
   resume (F17).** Wording only:
   - tray notification `src/launcher/tray.py:134`, "HelloWork search paused. Resume it from the app." →
     "HelloWork search paused. It continues after your next search, or when you resume the scans." (the app
     has no Resume button any more);
   - `src/launcher/tray.py:136`, "HelloWork paused: rate-limited. It resumes on its own later." → "HelloWork
     paused: rate-limited. It continues after a later search, once the wait is over.";
   - `src/launcher/tray.py:141`, "HelloWork paused: rate-limited. It is tried again later." → "HelloWork
     stopped: rate-limited. A later search tries again once the wait is over.";
   - `src/scheduler/service.py:147-153` (the `_paused` / `_paused_by_pause_all` comments: "stays paused
     until resumed on its card") and the `result.paused` branch comment and the three interruption log
     texts in `run()` ("resumed on the next tick", "will resume after its cooldown"): say the next search's
     scan continues it;
   - `src/scheduler/handlers.py:44-49` (`DispatchResult.paused` / `rate_limited` docstring);
   - `src/scan_control.py:11` ("survives restarts until resumed");
   - `frontend/src/api/core.ts:220-225` (the `ScanState` comment: "'interrupted' … is resumed automatically
     by the scheduler"). Comment only, but it is a frontend file: run the frontend checks.

### Files/components affected
- `src/scheduler/service.py`: the new method, the `_dispatch` parameter and the `adopt_pipeline_run` call;
  about 45 lines, plus the comments above.
- `src/scheduler/models.py:29`: the `trigger` comment gains `"with_search"` (and `"resume"`, `"after_scan"`,
  which it already lacks).
- `src/scheduler/handlers.py`, `src/scan_control.py`, `src/launcher/tray.py`, `frontend/src/api/core.ts`:
  wording only (point 6).
- No change to `src/api/routes/pipeline.py` or `src/api/routes/hellowork.py`.

### Required changes
As above. B1 must keep `adopt_pipeline_run`, `_dispatch`'s after-scan hook and `_start_pipeline_after_scan`;
B1's section already lists them as kept.

### Tests to add or modify
All new, in `tests/test_scheduler_service.py`. Each fails before, because no such method or chaining exists.

How the tests wait (F21). `wait` belongs to the **pipeline handler**, not the runner, because
`adopt_pipeline_run` calls `handler.wait(run_id)` (`service.py:457-479`). The tests therefore register
a fake pipeline handler whose `wait` blocks on a `threading.Event` (`release`) and then returns the chosen
`DispatchResult`. The chained scan is dispatched from inside the pipeline's dispatch thread, so a single
`join_dispatches()` may miss it. The fake HelloWork handler's `dispatch` sets an Event (`scanned`), and the
tests wait on it with a timeout. Where a test asserts that nothing was dispatched, it calls
`join_dispatches(timeout=5)` in a loop until no dispatch thread is alive, then checks the counters.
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
- `test_start_scans_with_search_leaves_running_and_rate_limited_scans_alone`: two cases (running; a future
  `rate_limited_until`), no dispatch, reasons returned. (Before Q13 this test also had a paused case.)
- `test_an_expired_rate_limit_marker_does_not_block`.
- `test_no_scan_is_chained_while_the_scheduler_is_paused_or_stopping`: after `pause_all()` (the tray, an
  erase, a cleanup) and after `stop()`, the user's run ends and nothing is dispatched.
- `test_a_chained_scan_is_skipped_if_the_scheduler_was_paused_before_it_started` (F23): the fake
  HelloWork handler's `is_running` returns False and, the first time it is read, sets `svc._paused`
  directly. That simulates a `pause_all()` landing right after the chain's checks; calling `pause_all()`
  itself there would deadlock on `_chain_lock`, which the chain holds. The execution is recorded `skipped`
  and `dispatch` is never called.
- **Q13:** `test_a_paused_scan_is_resumed_by_the_chain`: the fake handler's `is_paused()` returns True and
  `is_running()` False; when the adopted run ends, the handler is dispatched once and the execution has
  `trigger == "with_search"`. Fails before (no chaining), and would fail against the pre-Q13 plan.
- **Q13:** `test_resume_all_still_leaves_a_scan_paused_outside_pause_all_and_the_next_search_resumes_it`:
  `resume_all()` returns `[]` for a scan that was paused before `pause_all()`; then a search ends, and the
  chain dispatches it. This pins the two rules together: `resume_all` resumes only its own pauses, the
  chain resumes any paused scan.
- `test_a_mock_handler_is_chained`: a `MagicMock` handler (its `rate_limited_until` returns a Mock, not a
  string) is dispatched, so a test double is never read as rate-limited (same rule as
  `test_mock_handlers_are_never_read_as_paused`).
- `test_an_interrupted_scan_is_continued_by_the_chain`: the handler reports an `interrupted_checkpoint_id`,
  and dispatch goes through the same path.
- `test_the_completed_scan_starts_the_follow_up_search`: pins the existing after-scan hook, so B1 cannot
  remove it by accident.

Scanner level, no new test: `tests/test_hellowork_scanner.py::…::test_resume_skips_completed_slugs_and_completes`
and `::test_pause_survives_restart` already show that `run_scan()` continues a paused checkpoint (see
Evidence). They must stay green.

Tray, in `tests/test_launcher_tray.py` (F17): `:178` expects "HelloWork search paused. It continues after
your next search, or when you resume the scans."; `:179` expects "HelloWork stopped: rate-limited. A later
search tries again once the wait is over."; `:473` expects "HelloWork paused: rate-limited. It continues
after a later search, once the wait is over."

API level, in `tests/test_pipeline_run_starts_hellowork.py` with `isolated_app`, a fake runner and fake
handlers:
- `test_run_now_chains_the_hellowork_scan_after_the_search`: `POST /api/pipeline/run` returns 202; the scan
  is dispatched only once the fake run has ended.
- `test_a_failing_chain_never_changes_the_runs_response`: `start_scans_with_search` raises, and the route
  still returns 202 with the `run_id`. (The plan said 200 in both tests; the route answers 202,
  `src/api/routes/pipeline.py:63`.)

### Migration / compatibility
- A HelloWork checkpoint left `paused` by an older version (from the deleted card, or from "Pause scans"
  followed by a restart) is continued by the scan that follows the first search after the update (Q13).
  No data is migrated: the checkpoint row is read as it is.
- A checkpoint taken under another configuration is still discarded and the scan starts over
  (`src/hellowork/scanner.py:295-307`), as for any resume.

### Regression risks
- **Remaining overlap that existed before and is not created by this chain.** A user can still click
  "Lancer la recherche" while a scan runs (already possible today; "Scanner maintenant" is gone with #345
  F1b). The second search then runs during the scan, with the `jobs.db` contention described above. Both
  stores set `PRAGMA busy_timeout=5000` (`src/hellowork/staging.py:82`, `src/storage/sqlite.py:99`).

  This is not made worse here. Proposed follow-up (a new issue, since #345 is closed): grey out "Lancer la
  recherche" while a HelloWork scan runs.
- **A scan someone paused on purpose is resumed at the next search** (Q13, owner-accepted). Within one
  session, a scan paused by "Pause scans", an erase or a cleanup is still left alone, because
  `self._paused` stays set until `resume_all()`. After a restart that flag is gone, and the next search's
  scan continues it. Someone who wants HelloWork off removes its entry from `config/sources.yaml` (ADR 0037).
- HelloWork offers arrive about 30–35 minutes after the click, through the follow-up search. Until then the
  list shows the previous scan's HelloWork offers.
- A user who quits the app during the scan: the scan is interrupted, and the next click's chain continues
  it from its checkpoint.
- A HelloWork 429 records `rate_limited`. The following clicks leave the scan alone until the cooldown
  passes; the first click after it continues the scan.
- **Data cleanup answers 409 for about 30 minutes after each search** (F22). `POST /api/settings/data/cleanup`
  refuses while a scan runs (`_busy` → `"scan_running"`, `src/api/routes/settings.py:180-191, 206-208`), and
  every search is now followed by a ~30-minute scan. The card already shows that reason; the user retries
  later. The same 409 existed before during the daily scan.
- **A second search during the scan can skip the follow-up search** (F22). When the scan completes while
  that second search is still running, the after-scan hook does nothing (`self._pipeline_runner.is_running()`
  and `other_handlers_busy`, `service.py:706-730`). The HelloWork offers staged after the second search's
  snapshot then wait for the next click. When the second search ends, its own chain finds either the scan
  still running (left alone), or, if the scan has already finished, idle HelloWork, and starts a new full scan.
- **France Travail and Indeed are queried twice per click** (F22). The follow-up search is a full pipeline
  run, so it collects every source again about 30 minutes after the first. That doubles the queries these
  sites see per click, so Indeed's block safeguards (first 403/429 stops it for the run, circuit breaker)
  matter more. It was accepted with Q12 ("the existing after-scan hook starts the follow-up search").
  Limiting the follow-up to the staged HelloWork offers would be a separate change.
- **Residual race with `pause_all()`** (F23). The lock and the in-thread re-check leave a window of a few
  milliseconds, between the re-check and `run_scan()` taking its scan id. If an erase or cleanup calls
  `pause_all()` in that window, the scan starts during it. Consequences: "database is locked" contention.
  An erase step may fail, and the job stays pending and can be retried (`src/api/routes/privacy.py:119`,
  "the job stays pending and can be retried"). A cleanup may fail and is retried by the
  user. The scan may skip offers that it collects at its next run. No data is lost or left inconsistent.
  This needs an erase or cleanup click within milliseconds of a search's end.

### Acceptance criteria
- One click on "Lancer la recherche" starts the search at once.
- When the search ends, whatever its outcome, an idle HelloWork scan starts.
- A paused or interrupted scan is continued from its checkpoint by that same step (Q13).
- When the scan completes, one follow-up search starts and includes HelloWork's offers.
- The follow-up search starts no further scan.
- A running or rate-limited scan is left alone, and nothing is chained while the scheduler is paused
  (tray, erase, cleanup) or stopping.
- No scan started by this chain overlaps a search started by it.

### Out of scope / follow-ups
Disable "Lancer la recherche" while a HelloWork scan runs: proposed as a new issue (#345, which was to take
it, is closed).

## B5 — Docs for push B

### Problem statement
The README and docs describe daily runs, `background` settings and Start with Windows.

### Evidence (commands + output)
Re-checked on 23a2cbf (2026-12-07):
- `README.md:59-60, 68, 109-147` (`:126-128` now sends the reader to "Paramètres › Exécutions quotidiennes ›
  Lancer maintenant", which B3 deletes), `:244` (`autostart on`), `:258` (privacy table: "scheduled
  scans"), `:325` (`config/schedules.yaml` row);
- `docs/windows-app.md:12-13` (Pause/Resume scans), `:24-25` (catch-up scan), `:50` and `:93-99`
  (`autostart on`, running at logon);
- `docs/windows-installer.md:39-42` ("its schedules", **Start with Windows**), `:111` ("the daily search");
- `docs/reference.md:152` (HelloWork "own daily schedule"), `:227-245` (`pipeline_daily`, periods,
  `/api/settings/background`);
- `docs/architecture.md:183` (HelloWork "Own daily schedule");
- `docs/adr/0037-every-source-on-manual-searches-simpler-privacy.md` (table Q1–Q12; Q13 is new).
- `components/GettingStarted.tsx:6-7` says it mirrors `docs/windows-installer.md` "First run": keep the two in
  step with B3's text.

### Root cause
The docs follow the removed behaviour.

### Classification & severity
Docs.

### Proposed solution
- ADR 0037: add the manual-only and no-autostart sections, plus Q12 as refined: when the user's search ends
  (whatever its outcome), an idle HelloWork scan starts; when it completes, one follow-up search adds its
  offers; a follow-up search never starts another scan; the scan and the search never run together in this
  chain.
- ADR 0037: add a Q13 row to the decision table ("Resume it": the scan that follows each search continues a
  paused scan, like an interrupted one; lands in push B), and the rule that the chain still waits while the
  scheduler is paused (tray, erase, cleanup).
- README: delete the "Daily search in the background" section and the schedule table rows. HelloWork is
  scanned after each manual search, and a follow-up search adds its offers about 30–35 minutes after the
  click; a paused or interrupted scan continues at the next search. Remove `autostart on` (`:244`) and the
  pointer to "Exécutions quotidiennes" (`:126-128`).
- Windows docs: the tray app no longer starts at sign-in, and an existing entry is removed. No catch-up scan
  after a reboot: the next search continues it.
- `docs/windows-app.md:91-99` ("Running at logon"): rewrite. The app does not start at sign-in. At each
  start, the tray removes this installation's Run value; at its first start it also removes the 1.x task
  `FindYourJobWithAI_Backend` (Q14; retried at the next start if that failed).
  `schtasks /Delete /TN FindYourJobWithAI_Backend /F` is now only a fallback, for when the tray logged that
  it could not remove the task, or when the app is never started through the tray. The n8n task sentence
  stays as it is.
- `docs/reference.md`, `docs/architecture.md`: HelloWork is scanned after each search, not on a schedule;
  the scheduler is a manual dispatcher.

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
No doc promises an automatic run, and none points to a removed control (`grep -rn "Exécutions
quotidiennes\|autostart on\|Scan now\|daily_time" README.md docs/*.md` finds only ADR history).

### Out of scope / follow-ups
None.

---

## C1 — Remove Apprentissage (pause / reset learning)

### Problem statement
The card offers a pause and a reset that the owner removes (Q4). The owner's install shows "paused", so
personalization is currently skipped.

### Evidence (commands + output)
Re-checked on 23a2cbf (2026-12-07); only line numbers moved.
- `components/settings/LearningCard.tsx`, `RecordedActivity.tsx`.
- `src/api/routes/privacy.py:3-6, 37-84`.
- `src/privacy/learning.py` (98 lines).
- `src/pipeline/orchestrator.py:1348-1357` (`is_paused` skips personalization).
- `src/feedback/service.py:260-280` (`after_reset`, the stored `learning_reset_at`).
- `src/api/app.py:490-496` (`/api/session` learning fields).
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
   read-only filter with no UI. Move only `after_reset` into `src/feedback/service.py`, as a private
   helper, and delete `src/privacy/learning.py`. It reuses the module's existing `_parse`
   (`src/feedback/service.py:71-73`), which parses the same way (`Z` → `+00:00`, a naive time read as UTC)
   as the `_parse` in `learning.py:94-98`, so no second `_parse` is defined (F18).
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
  - `api/journal.ts:113-141` (also the `learning_paused` / `learning_reset_at` fields of `SessionState`,
    `:118-119`; no other frontend file reads them);
  - `pages/Settings.tsx`;
  - locales (`settings.learning.*`).
- Backend:
  - `src/api/routes/privacy.py`;
  - `src/privacy/learning.py` and `src/privacy/recorded.py` (deleted);
  - `src/feedback/service.py`, `src/pipeline/orchestrator.py`;
  - `src/storage/app_state.py:7, 100-110`;
  - `src/storage/data_classes.py:9-10, 95-104`;
  - `src/api/app.py:490-496`.

### Required changes
As above. The `derived` docstring line in `data_classes.py` becomes "deleted by Erase my activity".

### Tests to add or modify
- Delete `tests/test_privacy_learning.py` (8). It includes `:91`, which reads `settings.learning.pauseHelp` and
  would fail on the removed key. Move `test_reset_marker_separates_same_second_signals` and
  `test_after_reset_compares_instants` to `tests/test_feedback_reaches_personalization.py`, adapted to the
  stored marker.
- Delete `tests/test_recorded_view.py` (5) and `components/settings/__tests__/RecordedActivity.test.tsx`.
- `tests/test_privacy_erasure.py::test_api_erase_flow_and_423`: delete `:252-253` (the PUT to
  `/api/privacy/learning/pause`, which becomes 404) (F15). The `POST /api/privacy/erase/retry` that answers
  202 at `:257-258` still shows that the privacy routes are exempt from the erasure write lock.
- **New, fail before:**
  - `test_a_stored_pause_no_longer_skips_personalization`: `learning_paused=1` in `app_state`, and the run
    applies personalization;
  - `test_learning_routes_are_gone`: 404 for `/api/privacy/learning` and `/api/privacy/recorded`;
  - `test_session_has_no_learning_fields`.
- `pages/__tests__/Settings.test.tsx:163-178` (`pauses learning`, `resets learning only after a
  confirmation`): delete, with the `/privacy/learning*` routes of its fixture.

### Migration / compatibility
- The owner's install (paused) starts personalizing from feedback again at the next search.
- An existing reset marker keeps filtering earlier signals (owner, 2026-12-06: "Keep honouring it"). No UI
  shows it and none can change it. "Effacer mon activité" removes the signals themselves.

### Regression risks
The ranking changes for paused installs. That is intended (Q4).

### Acceptance criteria
No Apprentissage UI or route. Personalization runs whatever `learning_paused` holds.

### Out of scope / follow-ups
The feedback hint "ne modifie pas encore votre classement" (`translation.json:360`) may now be wrong.
Propose an issue: check what personalization does with feedback and fix the text. Not changed here.

## C2 — Redo "Effacer mon activité"

### Problem statement
- The text is dense and mentions calibration (a developer tool) and the lab.
- It deletes older backups, and only one long sentence says so.
- The running state shows raw step names ("DB_ERASED").

### Evidence (commands + output)
- `components/settings/EraseCard.tsx:27-31` (state: tracker, calibration, lab), `:81-108` (form and
  confirmation); re-checked on 23a2cbf. #345 F3 removed the Labo page (45a6d9c), so the lab checkbox here
  is the last lab control in the UI.
- `settings.erase.help`: "…et les anciennes sauvegardes de la base. Aucune sauvegarde n'est faite avant."
- `src/privacy/erasure.py`:
  - `:411-428`: `_old_backups` takes every `data/backups/jobs-*.db` dated at or before the request,
    including the labelled pre-migration copies, and unlinks them;
  - `:506`: the copies check.
- `src/storage/migrations.py:126-128` refuses a backup while `ERASURE_PENDING` exists.
- `src/api/routes/privacy.py:86-163`.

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
  works and calibration is kept. The route (`src/api/routes/privacy.py:149-150`) becomes
  `erasure.Scope(keep_tracker=body.keep_tracker, purge_lab=body.purge_lab)` (F16).
- `Scope.erase_calibration` stays, default False, for internal use and existing tests.
- `purge_lab` / `confirm_lab` stay in the API (the owner allows it); the UI never sends them.

### Files/components affected
`frontend/src/components/settings/EraseCard.tsx`, `api/journal.ts:143-162` (`ErasureStatus`,
`eraseActivity`; `lab_present` may stay in the type, unused), `locales` (`settings.erase.*` rewritten;
`eraseCalibration`, `purgeLab` and `confirmLab` deleted), `src/api/routes/privacy.py:8` (docstring) and
`:86-92` (`EraseIn`).

### Required changes
As above. Backup deletion itself is unchanged (Q6), and so are the verification steps.

### Tests to add or modify
- Replace `pages/__tests__/Settings.test.tsx:179-231` (`keeps the tracker and the calibration answers by
  default`, `erases activity only after a confirmation, with the chosen options`, `shows a blocked erasure
  and retries it`, `offers the lab purge only when a lab exists, with its own confirmation`) with:
  - `it('lists what is erased and kept, naming the database backups')`;
  - `it('has only the tracker option, on by default, and no calibration or lab option')`;
  - `it('erases after one confirmation that names the backups and sends keep_tracker only')`;
  - `it('shows a blocked erasure and retries it')` (kept).
- Backend: `tests/test_privacy_erasure.py` keeps its scope tests at module level. **New, fails before:**
  `test_the_api_ignores_erase_calibration_and_keeps_calibration_answers`.
- `tests/test_privacy_erasure.py::test_the_default_scope_keeps_the_tracker_and_the_calibration_answers`
  (`:76-77`) reads `body.erase_calibration` (F16). It now asserts `EraseIn(confirm=True).keep_tracker is True`
  and `not hasattr(EraseIn(confirm=True), "erase_calibration")`. The `erasure.Scope()` assertion (`:74`)
  stays, because `Scope.erase_calibration` stays.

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
Re-checked on 23a2cbf (2026-12-07):
- `components/settings/DeleteAllCard.tsx`.
- `src/api/routes/privacy.py:9-12` (docstring), `:166-287`.
- `src/privacy/delete_all.py` (288 lines).
- `src/api/app.py:111-123` (startup resume), `:363-379` (`_delete_all_active`, `delete_all_lock`),
  `:397-398` (middleware registration), and the `erasure_generation_header` check at `:355`.
- `src/launcher/core.py:48-52` (`SUPERVISED_ENV`, `RESTART_EXIT_CODE`).
- `src/launcher/run.py:39, 201-203, 363-365` (`INTENTIONAL_RESTARTS`).
- `src/api/app.py:81` (import), `:486-487` (`app.state.supervised`).

The uninstaller does not use it. `FindYourJob.iss:140-150` has its own delete-data prompt.

### Root cause
Product removal.

### Classification & severity
UI and code removal, P2. Contract: `/api/privacy/delete-all*` is removed.

### Proposed solution
1. Delete the module, the routes, the middleware, the startup resume, the launcher restart-on-75 logic,
   and the UI.

   Also delete `SUPERVISED_ENV`, which has no other reader. It is set by `src/launcher/run.py:473-475`,
   read into `app.state.supervised` at `src/api/app.py:487`, and used only by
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
      user name (`delete_all.py:1-6`). The `lab_suspension.resume` call and the rename are each wrapped in
      `try/except OSError`, which logs a WARNING ("could not set aside DELETE_ALL_PENDING.json: <error>")
      and goes on, so neither ever blocks the start (F24). If the rename failed, the warning shows again at
      the next start, which is the safe side;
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
  - `src/upgrade/config_migration.py:15-16` (docstring).
- Docs: `docs/architecture.md:91`.

### Required changes
As above. The `localStorage` key `fyj-delete-all-cleared` is no longer written. It is harmless and left.

### Tests to add or modify
- Delete `tests/test_privacy_delete_all.py` (15).
- Delete `tests/test_launcher.py::test_backend_asking_for_a_restart_is_restarted_on_its_port` (`:783`) and
  `::test_a_backend_that_keeps_asking_cannot_loop` (`:816`), the two restart-code tests (section header
  `:738`).
- Delete `pages/__tests__/Settings.test.tsx:232-334` (the seven delete-all tests, from `deletes all data only
  after a confirmation and asks for a restart` to `explains what to do when the deletion is still blocked
  after a restart`), with the `/privacy/delete-all*` routes of its fixture.
- **New, fail before:**
  - `tests/test_delete_all_removed.py::test_routes_are_gone` (404);
  - `test_a_leftover_pending_file_is_set_aside_once_and_the_app_starts`: the file is renamed, the
    `LAB_SUSPENDED` markers are removed, the DB opens, and a second start logs nothing.
  - `test_a_failing_rename_is_logged_and_the_app_still_starts` (F24): `Path.rename` patched to raise
    `PermissionError`; the WARNING is logged, the DB opens, and the app starts.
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
- README: re-checked 2026-12-07, it describes none of the four privacy actions (`grep -n -i
  "erase\|effacer\|delete all\|reset\|learning" README.md` finds only unrelated lines). Nothing to remove;
  add one line under "Data and backups" (`README.md:290`): "Paramètres › Effacer mon activité deletes your
  activity and the database backups made before it; collected offers, your profile and your tracker (if
  kept) stay."
- `docs/architecture.md:91`: "Settings › Delete all application data also removes it" goes.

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
| B4 | `feat(scheduler): scan HelloWork after the user's search` (committed second in push B) | B |
| B5 | `docs: manual searches only` | B |
| C1 | `feat(privacy): remove pause and reset learning` | C |
| C2 | `feat(frontend): redo Effacer mon activité` | C |
| C3 | `feat(privacy): remove Delete all` | C |
| C4 | `docs(adr): one privacy action left` | C |

**Owner decision (2026-12-06): "Three pushes A→B→C (Recommended)".** Each part is reviewed and pushed on its own.

**Owner decision (2026-12-07): "Red Team per push (Recommended)".** Push B and push C each get their own
implementation Red Team loop: the commits of the push are implemented, then reviewed by the Red Team, fixed
until it approves, and only then pushed. Push C starts from `origin/main` after push B has landed.

Push A landed on 2026-12-07 (1ef7f8b, c7d4cbe, 8117781, b8a10f9, 5439e17). **Push B is committed in the order
B1 → B4 → B2 → B3 → B5** (see "Implementation order and pushes"); the table keeps the ids. This plan file is
committed with push B's first commit (it was restored after 818a22b deleted it).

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
| 1.x Task Scheduler task `FindYourJobWithAI_Backend` | Deleted at the first tray launch on Windows (owner Q14); `logs/.legacy-task-checked` then stops further checks. |
| HelloWork checkpoint left `paused` (old card, or "Pause scans" + restart) | Continued by the scan that follows the next search (owner Q13). |
| `DELETE_ALL_PENDING.json` | Renamed to `.abandoned.json` once (paths, no content), with a warning and the lab markers lifted. Data it had not deleted stays (owner F4: "Log + document"). |
| `config/schedules.yaml` / `sources.yaml` edited by the user | Kept by the updater. Expert opt-out through `sources.yaml`. |

## Regression risks (overall)

- Unofficial sources start on upgraded installs, with a block risk. The breaker, the 429 cooldowns and
  Indeed's first-403 stop stay.
- No automatic retries or timed resumes. A paused or interrupted HelloWork scan is continued by the next
  search's chain (B4, owner Q13), a rate-limited one once its cooldown has passed. Nothing is chained while
  the scheduler is paused (tray, erase, cleanup).
- B4 chains the scan after the search, never during it (F1). Overlap is possible only when the user starts
  a second search during a scan, as already today; proposed as a new issue (#345 is closed).
- An abandoned pending delete-all leaves its remaining data, with a log line only (owner-accepted, F4).
- The ranking changes for an install where learning was paused.
- Wizard indices: clamp tests cover them.
- Large test deletions: each deleted test is listed above, and none is skipped or xfailed.
- Overlap with #345 Dashboard/Onboarding hunks: #345 has landed (closed 2026-12-07); the B/C hunks were
  re-checked against it in the 2026-12-07 revision.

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
2. Tray "Pause scans / Resume scans" may be redundant with manual-only. It was to be revisited with #345
   F1, which is closed: a new issue if wanted.
3. A per-source health summary (replacing the deleted per-source view) was left to #345 F1. #345 F1a
   (a2ec782) now names the failed or partial sources of the last run on the Today card; anything more is a
   new issue.
4. Disable "Lancer la recherche" while a HelloWork scan runs (B4 risks).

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

## Revision — 2026-12-07 (after push A and #345)

Base: `origin/main` 23a2cbf. Push A landed (1ef7f8b, c7d4cbe, 8117781, b8a10f9, 5439e17); #345 is closed.
The plan text above the round-1 verdict was edited in place, A1–A5 left as history. The earlier verdict and
disposition blocks are unchanged. Changes:

- Shared part: the revision base line; owner Q13 ("Resume it") and "Red Team per push" quoted, with what
  "pause" still means in the code (tray, erase and cleanup call `pause_all()`).
- Shared part: the HelloWork background now notes that #345 F1b removed the card; the only UI trigger left
  is `DailyRunsCard`.
- Push B commit order is now B1 → B4 → B2 → B3 → B5 (ids unchanged), so HelloWork can be scanned at every
  commit and B3's text is true when it lands.
- Files table: `service.py` gains B4; new rows for `tray.py` / `test_launcher_tray.py` and
  `test_scheduler_pause_resume.py`.
- Interactions: #345 F1b/F3/F2 marked landed; the cleanup commits checked (no B/C file removed); the 1.x
  start-up task note (dd41f67).
- What stays: the HelloWork card line is replaced by the backend routes with no pause/resume UI;
  `/api/scheduler/run/{id}` kept with no UI caller.
- B1: line numbers; `_terminal_logged`, the `_dispatch` checkpoint read and the unused imports added to the
  deletions; test list corrected (the renamed shipped-schedule tests, `test_scan_rate_limit.py`,
  `test_crash_resume.py`, `test_scheduler_pause_resume.py` importing helpers from a deleted file,
  per-test keep/adapt/delete); Migration and risks no longer cite the Resume button.
- B2: test file corrected (`tests/test_launcher_tray.py:38-85`, not `test_launcher.py`); route lines; 1.x
  Task Scheduler task recorded as out of scope.
- B3: line numbers; `GettingStarted` intro (daily search) and sources line (opt-in and cards, stale since
  A2/#345) added; `runScheduleNow` and the query keys removed outright; test list (Settings 88-131,
  GettingStarted, TodayCard mock, onboarding step 3 → 2).
- B4 (Q13): the `is_paused` exclusion is removed; evidence that `run_scan()` already continues a paused
  checkpoint (the same path as `/api/hellowork/resume`, two existing tests run: 2 passed); the
  `self._paused`, running and future rate-limit exclusions stay, with the reason (erase and cleanup rely
  on `self._paused`); tray notification and stale comments reworded; tests updated (paused case moved to
  "resumed", new `resume_all`-vs-chain and MagicMock tests, 202 not 200); Migration, risks, acceptance and
  follow-up (new issue, #345 closed) rewritten.
- B5: line numbers and the docs that still point to removed controls; ADR 0037 gets a Q13 row.
- C1–C3: line numbers only (`app.py`, `privacy.py`, `Settings.test.tsx`, `translation.json`, launcher
  restart tests); C2 notes the lab checkbox is the last lab control after #345 F3.
- C4: the README has no privacy-action text to remove; one line under "Data and backups" instead;
  `docs/architecture.md:91` named.
- Commit split: "Red Team per push" recorded; push B order; the plan file goes in with push B's first
  commit.
- Migration summary, overall risks and follow-ups: the paused-checkpoint row, Q13 behaviour, #345 references
  replaced with proposed new issues.
- Owner Q14 (2026-12-07, "Remove it at first launch") quoted in the Shared part. B2 extended:
  - new `src/launcher/legacy_task.py`: `schtasks /Query`, then `/Delete /TN FindYourJobWithAI_Backend /F`,
    as the deleted `uninstall_startup.py` did;
  - Windows only, guarded, non-fatal and logged; `run` and `platform` injectable, no console window, 15 s
    timeout;
  - `TrayApp` removes nothing unless given the object (only `__main__` passes it), so tests never run the
    real `schtasks`;
  - runs at every launch with no marker, since the launcher writes no state; idempotent;
  - matches the exact name with no installation check, because the 1.x task ran a source checkout, the
    name is unique to this product, and there is one per user;
  - five new tests; Migration, risks and acceptance updated; the "Out of scope" note replaced.
- B5: `docs/windows-app.md:91-99`: the `schtasks` command is now only a fallback.
- Migration summary gains the 1.x task row; the follow-up for the task is dropped (now in scope);
  Interactions and the files table point to B2.

## Red Team verdict — round 3 (plan)

VERDICT: REQUEST_CHANGES · PLAN_SHA256: 19b37f6cc2a2411ec9767167ce63d7988fb4565c254a45a224f8321f0878e741 · base 23a2cbf · F1–F11 resolved

- F12 · medium · B1 tests: `test_onboarding_api.py::test_other_settings_are_kept` uses `/api/settings/background` (B1 red).
- F13 · medium · B1 tests: `test_crash_resume.py` relies on automatic dispatch in the agent, the parent and the trigger assertions (timeouts).
- F14 · medium · B1 tests: `test_scheduler_pipeline_daily.py` / `test_scheduler_service.py` need an explicit keep/adapt/delete list (PipelineHandler tests, after-scan tests driven by `_tick`).
- F15 · medium · C1 tests: `test_privacy_erasure.py:252-253` calls `/api/privacy/learning/pause`.
- F16 · medium · C2: `test_privacy_erasure.py:77` and `routes/privacy.py:148` use `erase_calibration`.
- F17 · medium · B4: tray texts `tray.py:136, :141` promise timed resumes; `test_launcher_tray.py:474` pins them.
- F18 · low · C1: reuse the existing `_parse` in `feedback/service.py` (no redefinition).
- F19 · low · B1: status response keeps `source_breakers`.
- F20 · low · B2: tray quit test toggles the removed item; log a failing `/Query`; state the start-up delay or move it off the UI thread.
- F21 · low · B4 tests: `wait` is on the pipeline handler; join chained dispatch threads in a loop.
- F22 · low · B4 risks: cleanup 409 during the scan, skipped follow-up on a second search, double FT/Indeed collection.
- F23 · low · B4: check-then-dispatch race with `pause_all()`; lock or residual risk.
- F24 · low · C3: rename failure must be caught and logged.

## Dispositions — round 3

F12: accepted — fixed in B1 Tests to add or modify (`test_other_settings_are_kept` writes `background` by hand, PUTs the step, reads the file)
F13: accepted — fixed in B1 Tests to add or modify (`test_crash_resume.py`: agent `trigger_manual("hellowork_daily")`, parent `resume_source("hellowork")`, tick loop removed, executions `[("interrupted","manual"),("completed","resume")]`, comments reworded)
F14: accepted — fixed in B1 Tests to add or modify (explicit move / move-and-adapt / delete list for `test_scheduler_pipeline_daily.py`; per-test list for `test_scheduler_service.py:444-1083`; new `test_both_shipped_schedules_are_manual_only`)
F15: accepted — fixed in C1 Tests to add or modify (delete `test_privacy_erasure.py:252-253`; the retry 202 at `:257-258` keeps the exemption covered)
F16: accepted — fixed in C2 Proposed solution (route builds `Scope(keep_tracker, purge_lab)`) and C2 Tests (`:76-77` asserts `keep_tracker is True` and no `erase_calibration` attribute)
F17: accepted — fixed in B4 Proposed solution 6 (`tray.py:136, :141` reworded with the reviewer's texts) and B4 Tests (`test_launcher_tray.py:178, :179, :473`; the reviewer's `:474`/`:168` are `:473`/`:179` on 23a2cbf)
F18: accepted — fixed in C1 Proposed solution 3 (move only `after_reset`; reuse `feedback/service.py:71-73` `_parse`)
F19: accepted — fixed in B1 Required changes 5 (the route still adds `source_breakers`; response `{schedules, paused, source_breakers}`)
F20: accepted — fixed in B2 Proposed solution, Files, Tests, Migration, Risks (`test_tray_quit_stops_the_launcher_and_the_icon` asserts the item is absent, `toggle_autostart` deleted; absent-task `/Query` output logged once; removal runs on its own daemon thread, chosen over accepting a 30 s delay; once-only via `logs/.legacy-task-checked`, correcting the earlier "no marker" claim with the `HINT_MARKER` precedent at `tray.py:37, 262-269`)
F21: accepted — fixed in B4 Tests to add or modify (fake pipeline handler's `wait` blocks on an Event; tests wait on an Event set by the fake HelloWork `dispatch`, and loop `join_dispatches` before asserting no dispatch)
F22: accepted — fixed in B4 Regression risks (cleanup 409 during the scan; skipped follow-up and possible new full scan after a second search; FT/Indeed queried twice per click)
F23: accepted — fixed in B4 Proposed solution 2 (`_chain_lock` shared by `pause_all` and `start_scans_with_search`, plus an in-thread re-check that records `skipped`), B4 Tests (new race test), B4 Regression risks (residual millisecond window explained with evidence: `is_running` turns true only inside `run_scan`, which also clears earlier pause requests, `scanner.py:202-217`)
F24: accepted — fixed in C3 Proposed solution 2 step 3 (`try/except OSError` around the marker removal and the rename, WARNING logged, never blocks the start) and C3 Tests (`test_a_failing_rename_is_logged_and_the_app_still_starts`)

## Red Team verdict — round 4 (plan)

VERDICT: APPROVE · PLAN_SHA256: e5fd0ca0742c566559e8f8051583a64cefefb7d4ef1c80bd744151c26be3336b (approved hash; text below this line is bookkeeping) · base 23a2cbf · F12–F24 resolved

- F25 · low · B2 marker path is `logs/launcher/.legacy-task-checked` (`self.launcher.s.logs_dir`), not `logs/.legacy-task-checked`.
- F26 · low · B4: `trigger_manual` passes `recheck_paused=(trigger == "with_search")` to `_dispatch`; in `run()` take `_chain_lock`, and if `_paused` is set, `skip_execution(exec_id, reason="scheduler paused")` and return before `handler.dispatch()` and the after-scan hook; `start_scans_with_search` checks `_paused`, `is_running()`, `rate_limited_until`, enabled definition, in that order.
- F27 · low · line refs: `test_crash_resume.py:159-162`; `test_privacy_erasure.py:73`.
- F28 · low · B2 accepted risk: a task `/Query` cannot read is treated as absent and not retried; the logged output and the B5 fallback command cover it.

Status: Approved for implementation (2026-12-07); F25–F28 are applied during implementation. Done: push B 8d0af50, push C c2db26c (closes #344), 2026-12-07.

## Red Team verdict — round 1 (implementation, push B)

VERDICT: APPROVE · REVIEWED_SHA: 8d0af506a18c5dc12335fd14ea760965493022b8

- I1 · low · `legacy_task._run` decodes schtasks output as cp1252 (UnicodeDecodeError on OEM bytes) — fixed in 6d063ce (push C).
- I2 · low · stale `retry_max` wording in `_dispatch` — fixed in 644c986 (push C).

## Red Team verdict — round 1 (implementation, push C)

VERDICT: APPROVE · REVIEWED_SHA: a232cdd1ef644672bdf25ef4215e572c2d4429a9 (pushed after a clean rebase onto e08d0ff, identical range-diff, as c2db26c)

- I1, I2 resolved.
- J1 · low · `data_classes.py` docstring still named delete all — fixed in ad495b6.
