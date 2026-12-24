# Design: "Trier en 5 minutes"

Status: **approved** by the owner (2026-12-23). Nothing is built yet.

## Why

The app finds and filters offers well, but reviewing them is slow, so it is hardly used. Every
visit shows the same long list, with nothing to say what is new, few facts per offer, and one page
load per offer.

**Goal:** open the app, review what arrived since last time, and stop with nothing left to check.

Measured on the 360 offers kept by the search of 2026-12-23 (read-only copy):

| Fact | Value |
|---|---|
| Offers shown by default ("Pertinentes et plus") | 258 |
| Of these, first stored that day | 134 |
| Top 20 offers more than 14 days old | 16 |
| Offers where the seniority factor (15 % of the score) is neutral | 358 of 360 |
| Offers where the experience factor (10 %) is neutral | 201 of 360 |
| Offers whose distance from home can be estimated | 318 of 360 |
| Cards visible at once in the default window | about 3 |

## Goals

1. A **Nouveautés** view that empties as offers are reviewed and remembers progress.
2. Read an offer without leaving the list.
3. Cards that answer "is it worth opening?": distance, contract, salary, remote work, age.
4. Recent offers rank above equally good old ones.
5. The "level" part of the score uses the evidence offers really contain.

## Not in this project

- No "Écarter" / Hide button: it was removed on purpose (ADR 0017, amended).
- No learning. What was seen never changes a score, a filter or the order.
- No grouping of near-identical offers, applications board, backups or dashboard redesign.
- No new dependency, job source or hard filter. No offer is newly rejected.

It would be a failure if a good offer disappeared without being seen, or if reviewing took more
clicks than today.

## Approaches considered

**Remembering what was seen**

| | How | Trade-off |
|---|---|---|
| **A. Per offer (chosen)** | An offer is seen once opened | Progress survives closing the app. Stores one date per offer |
| B. One date | "New" = stored since the last "J'ai tout vu" | Simplest, but a half-reviewed list of 134 starts again from zero |
| C. Automatic date | Each visit resets "new" | No click, but a short visit silently hides unseen offers |

**Freshness**

| | How | Trade-off |
|---|---|---|
| **A. List order only (chosen)** | The list sorts by score minus an age penalty | The score stays reproducible (ADR 0002) |
| B. A sixth score factor | Age inside the score | The same offer's stored score would change every day |
| C. Sort by date | Newest first | Weak recent offers would bury strong ones |

**Layout**

| | How | Trade-off |
|---|---|---|
| **A. List and offer side by side (chosen)** | See the sketch below | Best use of the 1280 px window; needs a narrow fallback |
| B. Expand the card in place | Description opens inside the list | The list jumps, and long descriptions push it away |
| C. One card at a time | Swipe-like | Fast, but no comparing or overview |

## What the person sees

Invented offers:

```text
Offres                                                      [Rechercher…]  [Filtres ▾]
[ Nouveautés 12 ]  [ Toutes 258 ]  [ Suivies 3 ]                 Tout marquer comme vu
┌───────────────────────────────┬────────────────────────────────────────────────────┐
│ ● Technicien support     91   │ Technicien support                             91  │
│   Acme · Lyon                 │ Acme · Lyon · à 12 km · vue sur Indeed             │
│   12 km · 24–28 k€ · 2 j      │ [Voir l'offre d'origine]  [À postuler]  [Statut ▾] │
├───────────────────────────────┤                                                    │
│ ● Administrateur réseau  88   │ Pourquoi cette offre ?                             │
│   Globex · Villeurbanne       │  + À 12 km de chez vous (estimation)               │
│   18 km · Hybride · 5 j       │  + Compétences : Windows, Linux                    │
├───────────────────────────────┤  ! Expérience non précisée                         │
│   Technicien réseau (vue) 84  │                                                    │
│   Initech · Lyon · 9 j        │ Description …                                      │
└───────────────────────────────┴────────────────────────────────────────────────────┘
```

### Views

- **Nouveautés**, **Toutes** and **Suivies** replace the "Candidatures suivies uniquement"
  checkbox. The page opens on Nouveautés when it holds something, else on Toutes.
- Search, tier, work mode, country, département and expired offers move under **Filtres**, which
  shows how many are active. They behave as today.
- An empty Nouveautés says "Vous avez tout vu" and links to Toutes. It is the success state.
- The dashboard card states the number of new offers and links to Nouveautés.

### Seen offers

- An offer becomes seen when the person opens it (click, keyboard, or link from the dashboard) or
  gives it an application status. Showing it in the list does not count.
- An opened offer stays in place, dimmed, until the page is opened again, so the list never
  shifts under the cursor.
- **Tout marquer comme vu** asks for confirmation with the number of offers, and is available only
  in Nouveautés with no other filter active. Offers stored after the page was opened stay new.

### Two panes

- From a 1100 px window: a list of about 360 px, and the offer beside it. Each pane scrolls alone.
- Below 1100 px (the window can shrink to 900): list only, and an offer opens full width as today.
- `/jobs/:id` keeps working. On a wide window it opens the offer beside the list.
- With nothing selected, the right pane invites the person to choose an offer. The first offer is
  not opened automatically, which would mark it as seen.
- Going back keeps the filters and the scroll position (the filters are lost today).
- Keyboard: `↑`/`↓` or `j`/`k` previous and next, `o` original offer, `a` "À postuler". Inactive
  while typing in a field. Focus stays visible and the selected card carries `aria-current`.

### Cards

| Fact | Shown when | Otherwise |
|---|---|---|
| Distance ("12 km", "≈ 40 km" when only the département is known) | Distance can be estimated | Place name |
| "Télétravail" or "Hybride" | The location rules detect it | Nothing |
| Contract | The offer states it; same labels as the offer page today | Nothing |
| Salary ("24–28 k€") | A yearly amount of at least 12,000 € | Nothing: some sources give monthly amounts |
| Age | A date is known | Nothing |

- The place comes from the resolved commune, so source codes such as "B8" disappear.
- The score stays. The tier label leaves the card, since the number already says it.
- "Situé en France : correspond à votre lieu préféré" becomes "À 12 km de chez vous (estimation)"
  when the distance is known.

## How it works

### Seen state

- New nullable column `jobs.seen_at`. A new search never overwrites it, like `application_status`.
- It is personal data: declared in `src/storage/data_classes.py` and cleared by "Effacer mon
  activité", after which every listed offer counts as new again.
- **First start:** offers first stored more than 7 days earlier are marked seen, so the first visit
  is not flooded. This one-shot migration triggers the existing copy of the database; without disk
  space for the copy it waits for a later start, as today.
- `GET /api/jobs`, `/count` and `/countries` accept `new_only=true`, plus an optional
  `opened_at=<time>`: the result then also includes offers seen since that time. This keeps the
  pages stable while offers are being reviewed.
- `PUT /api/jobs/{id}/seen` marks one offer. `POST /api/jobs/seen` with
  `{"stored_before": <time>, "min_tier": "relevant"}` marks the offers Nouveautés lists for that
  tier, stored up to that time. An offer below the tier was never shown, so it stays new and
  appears if its score rises later. The request is refused if a search finished after that time,
  because its offers were stored earlier but never shown.

### Card facts

`JobDetailOut` gains optional fields: `is_new`, `distance_km`, `distance_approximate`,
`place_name`, `remote_kind`. The distance comes from `location_distance.assess`, already used by
the filter and the score, so the three cannot disagree. It is computed for the returned page only
(about 3 ms per offer, then cached). Without a saved home, or on error, the fields are null and the
list still loads.

### Order of the list

```text
order = final_score − penalty(age)
penalty = 0 up to 3 days, then rises evenly to 0.10 at 30 days
```

- Age uses `freshness_reference` (ADR 0012). Unknown age: no penalty.
- Applied when the list is read, after the tier filter and before paging. The displayed score, the
  tier and what is listed do not change. Text search keeps its relevance order.
- It is a pure function in a new module, `src/pipeline/list_order.py`. The settings live in
  `config/scoring.yaml`, with the same defaults in code for older configuration files.

Simulated effect on the top 20:

| Penalty | Offers of 7 days or less | Older than 14 days | Kept from today's top 20 |
|---|---|---|---|
| None (today) | 3 | 16 | 20 |
| 0.05 | 4 | 14 | 18 |
| **0.10 (chosen)** | 6 | 11 | 15 |
| 0.15 | 8 | 7 | 11 |

0.10 is a moderate choice. The effect is limited because only 40 of the 360 offers are 3 days old
or less; Nouveautés is what really brings recent offers forward.

### Level factor

`seniority_match` and `experience_fit` become one factor, `level_fit`:

1. Years of experience known: today's curve.
2. Else wording in the text. "Débutant accepté", "jeune diplômé" or "première expérience" gives
   0.9; "expérience significative", "solide expérience" or "profil confirmé" gives 0.3. Both
   kinds, or neither: 0.5.
3. Negated forms ("débutant non accepté") do not count as entry-level.
4. The wording is used only when the highest target level is junior or below. For other profiles
   it stays neutral.

This wording **only ranks, it never rejects**: it is read by the score, not by the career-level
gate. The existing penalty for a title above the targets is unchanged.

Offers with level evidence go from 44 % to 67 %. Weights become location 0.35, domain 0.25, skills
0.25 and level 0.15, which keeps the stated priority order. Of six weightings simulated, it is the
only one where no currently shown offer falls below the "Pertinente" threshold (19 rise above it).
The simulation adjusted the stored scores; PR 5 repeats it with the real scoring code.

Correction found while planning: with these weights alone, an offer at the nearest place would lose to
a remote one with better skills. The nearest-place bonus therefore goes from 0.08 to 0.10. Simulated
again: still no shown offer lost, 20 rise above the threshold.

Two limits to know:

- **The gain is modest:** 18 of today's top 20 stay. Most of the benefit is further down the list.
- **Scores rise overall:** "Exceptionnelle" would go from 62 to 104 offers. The upper thresholds
  must be raised so its share stays close to today's. The 60 threshold, which decides what is
  shown, does not move. `frontend/src/utils/scoreToTier.ts` mirrors the thresholds.

There is no good automatic check of ranking quality: the 100 offers labelled in November hold only
11 "accept" and were made under an older profile. The owner therefore compares the top 30 before
and after, and this step is dropped if the new order is not better.

## Delivery

Five pull requests, one after the other, each useful alone:

| # | Pull request | Touches |
|---|---|---|
| 1 | Card facts and the distance explanation | API, `explain.py`, card |
| 2 | Two panes and keyboard | Frontend only |
| 3 | Seen state, Nouveautés, dashboard count | Database, API, frontend |
| 4 | Freshness in the list order | `list_order.py`, API, configuration |
| 5 | Level factor and thresholds | Scoring, configuration, frontend labels |

- This work is not in the roadmap, so PR 1 first adds it to `docs/vision.md`, before phase 2.
- PRs 3, 4 and 5 each add a short ADR and update `docs/architecture.md`.
- PRs 4 and 5 change the shipped `scoring.yaml`, so they follow the rules of
  `src/upgrade/config_migration.py`. Edited files from older versions keep working.
- Runs stored before PR 5 keep their old factors, and the offer page still displays them.

## Tests

- **Seen:** survives a new search; cleared by "Effacer mon activité"; the first start marks only
  old offers; an offer stored after opening stays new; paging skips and repeats nothing while
  offers are being marked.
- **Independence:** marking offers seen changes no score and no order.
- **Card facts:** null without a home; approximate for a département; a monthly salary is hidden.
- **Order:** 3 and 30 day limits, unknown and future dates, unchanged score and tier, text search
  order untouched.
- **Level:** each wording, negations, conflicting wording, a senior profile, and no offer newly
  rejected. In `tests/test_location_priority_protection.py` only the pinned weights, factor names and
  bonus change; every assertion about which offer ranks first stays.
- **Frontend:** wide and narrow layouts, deep link, keyboard ignored in fields, filters kept on
  return, no serious accessibility violation.
- Tests use temporary databases and made-up profiles. Each visible change is also checked in the
  running app, in light and dark themes.

## Done when

- A new offer is visible in one click, and Nouveautés can be brought to zero.
- At 1280 × 860, at least six cards are visible beside a readable offer.
- Reviewing offers never requires leaving the list.
- The set of offers listed is unchanged by PRs 1 to 4. PR 5 may add offers above the threshold; any
  offer it would drop is shown to the owner first.

## Left to the builder

Exact spacing, colours within the existing tokens, component names, the confirmation wording, and
the final upper thresholds in PR 5 (reported in the pull request).
