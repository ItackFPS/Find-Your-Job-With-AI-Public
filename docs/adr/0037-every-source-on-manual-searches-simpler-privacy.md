# 0037 — Every source on, manual searches, simpler privacy actions

Status: accepted (owner decisions of 2026-12-04 to 2026-12-07 on issue #344). Supersedes
[0032](0032-temporary-collection-freeze.md). Amended by
[0038](0038-collect-at-sign-in.md) (2026-12-23: an opt-in collection at sign-in). Amends [0036](0036-job-sources.md): unofficial sources no longer
ship off and have no opt-in (plan rule I1 is withdrawn).

## Context
After an update the user had to click "Réactiver" four times before anything was collected (the collection
freeze, ADR 0032), then turn Indeed and HelloWork on one by one in Paramètres › Sources (plan rule I1). The
Paramètres page also offered settings the owner judged unnecessary: the model card, learning pause and reset,
"Supprimer toutes les données", the daily time and the Windows start-up entry.

## Decision
The owner's answers (2026-12-05 to 2026-12-07), with the part of #344 that carries each one:

| # | Question | Answer | Lands in |
|---|---|---|---|
| Q1 | The collection freeze | "Delete it completely": no freeze module, no `/api/collection/*`, no freeze check or notice anywhere | push A |
| Q2 | Unofficial sources (Indeed, HelloWork) | "Always on": a source is on when `config/sources.yaml` provides it; stored `unofficial_sources` choices are ignored | push A |
| Q3 | Their terms-of-use notice | "README only" (Known limitations) | push A |
| Q4 | Apprentissage | "Pause/reset module only": the pause and reset code, API and UI go; personalization from feedback always runs; a reset date already stored stays a read-only filter | push C |
| Q5 | Effacer mon activité options | "Tracker checkbox only"; calibration answers are always kept | push C |
| Q6 | Pre-erasure backups | "Delete, but say it" | push C |
| Q7 | Supprimer toutes les données | "Remove all code now"; a leftover pending procedure is abandoned with a log line (F4) | push C |
| Q8 | First-run wizard | "Yes, here": the Sources and Rapprochement steps go; an old stored step is clamped to the last step | push A |
| Q9 | Other Paramètres cards | Remove them: manual searches only (no automatic daily search), no daily time, the Windows start-up entry removed | push B |
| Q10 | Embedding model | "Auto-download at start": the backend starts the download when the model is missing; no UI | push A |
| Q11 | Breaker reset button | "Drop the button"; the route stays | push A |
| Q12 | HelloWork with manual searches | "Scan after search": when a search ends, the HelloWork scan starts; its end starts a follow-up search | push B |
| Q13 | A paused HelloWork scan | "Resume it": the scan that follows each search continues a paused scan from where it stopped, like an interrupted one | push B |
| Q14 | The 1.x start-up task | The tray app deletes the Task Scheduler task `FindYourJobWithAI_Backend` once, like the registry entry | push B |

Rules that follow:

- A source is on when its configuration provides it: an official source and Indeed when `config/sources.yaml`
  lists it as `active`, HelloWork when the file lists it. Nothing in `data/settings.json` turns one off.
- The expert opt-out is the configuration: `active: false` on Indeed, or no `hellowork` entry. An edited
  `config/sources.yaml` survives updates. A source switched off this way has its stored offers hidden, as
  ADR 0035 says for any source that is off.
- Collector validation (`src/collectors/validation.py`, `docs/collector-validation.md`) stays as a record of
  what each collector was checked against; it no longer gates collection.

### Manual searches only (Q9, Q12, Q13)
- Nothing runs on its own: the scheduler has no loop, no startup run, no daily run and no retry. It records
  executions and dispatches on request. `config/schedules.yaml` keeps its two schedules (ids unchanged, so
  their history stays); `startup_policy` and the retry fields are read by nothing. `/api/settings/background`
  is removed; a stored `background` key stays in `data/settings.json`, unread.
- When a search the user started ends, whatever its outcome, an idle HelloWork scan starts (trigger
  `with_search`); when it completes, one follow-up search adds its offers. A follow-up search never starts
  another scan, and in this chain the scan and the search never run together, so they do not compete for
  `jobs.db`.
- The scan that follows a search continues a paused, interrupted, or rate-limited scan whose cooldown has
  passed (Q13). The chain still waits while the scheduler is paused: the tray's "Pause scans", an erase or a
  data cleanup in progress. A scan is not chained while it runs or while its rate-limit cooldown is ahead.

### No start with Windows (Q9, Q14)
- The app never starts at sign-in. The tray menu item, `PUT /api/settings/autostart` and
  `autostart on` are removed; `autostart off` stays for the uninstaller.
- At each start the tray removes this installation's `Run` value (another copy's is left alone). At its first
  start on Windows it deletes the 1.x task `FindYourJobWithAI_Backend` (exact name, no pattern), on its own
  thread, and records the outcome in `logs/launcher/.legacy-task-checked`; a failure is logged with the manual
  command and retried at the next start.
- Accepted risk: a task that `schtasks /Query` cannot read is treated as absent and not retried. The logged
  `/Query` output and the fallback command `schtasks /Delete /TN FindYourJobWithAI_Backend /F`
  (`docs/windows-app.md`) cover it.

### Privacy actions: only "Effacer mon activité" (Q4–Q7)
- **Apprentissage (Q4).** The learning pause and reset, their API (`/api/privacy/learning*`), the
  recorded-activity view (`/api/privacy/recorded`) and their UI are removed, and `/api/session` no longer
  reports them. Personalization from feedback always runs; a `learning_paused` value an older version stored
  is ignored. A reset date already stored in `app_state.learning_reset_at` stays a read-only filter: signals
  recorded before it never reach learning (owner, F2: "Keep honouring it"). Nothing can set a new one. The
  columns stay, so there is no migration.
- **Effacer mon activité (Q5, Q6).** One option, "Conserver mon suivi de candidatures" (on by default). The
  calibration answers are always kept, and `POST /api/privacy/erase` no longer accepts `erase_calibration`
  (an older client sending it is ignored). The lab purge is no longer offered in the interface; `purge_lab`
  stays in the API. The database backups made before the erasure are still deleted, and both the card's
  erased list and its confirmation say so.
- **Supprimer toutes les données (Q7).** Removed with all its code: the module, `/api/privacy/delete-all*`,
  the middleware, the startup resume, and the launcher's restart on exit code 75 (`FYJ_SUPERVISED`). The
  uninstaller's "delete the data too?" prompt remains the way to remove everything.
- **An abandoned pending delete-all (F4: "Log + document").** A `DELETE_ALL_PENDING.json` an older version
  left (requested, then blocked, and not finished before the update) is not finished. At start the backend
  logs one WARNING, lifts the `LAB_SUSPENDED` markers it wrote (unless an erasure is pending), and renames
  the file `DELETE_ALL_PENDING.abandoned.json`, kept as evidence. That file holds no content (no offers,
  profile or feedback) but holds paths, sizes, counts and check results; a path may contain the Windows user
  name. Whatever the procedure had not yet deleted stays in the data folder, with the logs, the backups and
  `config/*.local.yaml`. Remedy: uninstall and choose to delete the data, or delete the data folder.

## Consequences
- A fresh or upgraded install collects from every configured source at its first search, Indeed and HelloWork
  included. An install that had declined them starts collecting them. The existing safeguards against a
  blocking site still apply: Indeed's first 403 or 429 stops its searches for the run, HelloWork waits out a
  429, and the circuit breaker pauses a failing source.
- The `unofficial_sources*` and `collection_freeze` keys an older install wrote stay in `data/settings.json`,
  unread.
- Settings › Sources is gone, with its per-source "last search" view; the breaker resumes on its own.
- An install with a missing model downloads about 470 MB in the background at start; its progress is in the
  backend log.
- HelloWork offers arrive about 30–35 minutes after a search is started, through the follow-up search. A scan
  someone paused on purpose before a restart is continued by the next search's scan (Q13); to keep HelloWork
  off, remove its entry from `config/sources.yaml`.
- A user who relied on the app starting at sign-in, or on a 1.x logon task, opens the app by hand.
