# 0040 — The offers list puts recent offers before equally good old ones

Status: accepted (owner approval of 2026-12-23, `docs/design/2026-12-23-triage-design.md`). Compatible
with [0002](0002-stored-score-is-deterministic.md): the stored score stays reproducible.

## Context
The list was ordered by score alone. On a real list of 258 offers, 16 of the first 20 were more than 14
days old and 3 were 7 days old or less, while an application sent early has better chances.

## Decision
- The list is ordered by `final_score − penalty(age)`. The penalty is 0 up to 3 days, then rises evenly
  to 0.10 at 30 days.
- Age follows `freshness_reference` ([0012](0012-freshness-dates.md)): the source's date, else
  the first sighting. Unknown age: no penalty. It is counted in whole UTC days, so the order does not
  move between two pages.
- It is applied when the list is read, after the filters and before paging. The displayed score, the tier
  and what is listed do not change. Text search keeps its relevance order, Suivies its own. The dashboard's
  best matches are the first offers of the same list.
- The settings are `list_order` in `config/scoring.yaml`; the defaults in code serve older files.

## Rejected
- Age inside the score: the same offer would get a different score each day (ADR 0002).
- Sorting by date: weak recent offers would bury strong ones.
- A penalty of 0.05 changes almost nothing; 0.15 replaces 9 of the first 20 offers.

## Consequences
- On the same list, 6 of the first 20 are now 7 days old or less, 11 are more than 14 days old, and 15 of
  the 20 are kept.
- A card may show a higher score than the card above it.
- Code: `src/pipeline/list_order.py`, called by `src/api/routes/jobs.py`.
