# 0039 — The app remembers which offers were opened

Status: accepted (owner approval of 2026-12-23, `docs/design/2026-12-23-triage-design.md`). Compatible
with [0034](0034-remove-personal-learning.md) and [0035](0035-persistent-job-list.md).

## Context
The job list is persistent (ADR 0035): each search adds a few offers to hundreds already read. Nothing
told them apart, so every visit started again from the top of the same list.

## Decision
- **One date per offer.** `jobs.seen_at` is set the first time the user opens the offer or gives it an
  application status. Appearing in the list does not count. An offer without it is new.
- **Display only.** It feeds the Nouveautés view, its count and the marker on the cards. No filter,
  score, order or search reads it: this is not the learning removed by ADR 0034.
- **The marks follow the offer.** When a run keeps another copy of the offer (deduplication, for
  example a better-ranked source now lists it), the seen date and the application status move to the
  kept copy; marks the kept copy already has win.
- **The list never shifts.** Offers opened during a visit stay in Nouveautés, dimmed, until the page is
  opened again (`opened_at` on `GET /api/jobs`).
- **Marking everything is bounded.** "Tout marquer comme vu" sends the time the list was loaded: nothing
  stored later is marked, and the server answers 409 when a search finished since.
- **Personal data.** `seen_at` is listed in `src/storage/data_classes.py` and cleared by "Effacer mon
  activité".
- **First start.** Offers more than 7 days old at the update are marked seen, once, so that the view
  does not open on the whole history (`src/storage/migrations.py`; as for every data
  migration, a large database is copied first).

## Consequences
- An offer opened by mistake cannot be made new again.
- After "Effacer mon activité", every offer is new again.
- Code: `src/storage/sqlite.py` (`mark_seen`, `mark_all_seen`, `move_user_marks`), `src/api/routes/jobs.py`,
  `frontend/src/pages/Jobs.tsx`.
