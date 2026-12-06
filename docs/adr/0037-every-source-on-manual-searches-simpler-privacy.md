# 0037 — Every source on, manual searches, simpler privacy actions

Status: accepted (owner decisions of 2026-12-04 to 2026-12-06 on issue #344). Supersedes
[0032](0032-temporary-collection-freeze.md). Amends [0036](0036-job-sources.md): unofficial sources no longer
ship off and have no opt-in (plan rule I1 is withdrawn).

## Context
After an update the user had to click "Réactiver" four times before anything was collected (the collection
freeze, ADR 0032), then turn Indeed and HelloWork on one by one in Paramètres › Sources (plan rule I1). The
Paramètres page also offered settings the owner judged unnecessary: the model card, learning pause and reset,
"Supprimer toutes les données", the daily time and the Windows start-up entry.

## Decision
The owner's answers (2026-12-05/06), with the part of #344 that carries each one:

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

Rules that follow:

- A source is on when its configuration provides it: an official source and Indeed when `config/sources.yaml`
  lists it as `active`, HelloWork when the file lists it. Nothing in `data/settings.json` turns one off.
- The expert opt-out is the configuration: `active: false` on Indeed, or no `hellowork` entry. An edited
  `config/sources.yaml` survives updates. A source switched off this way has its stored offers hidden, as
  ADR 0035 says for any source that is off.
- Collector validation (`src/collectors/validation.py`, `docs/collector-validation.md`) stays as a record of
  what each collector was checked against; it no longer gates collection.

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
