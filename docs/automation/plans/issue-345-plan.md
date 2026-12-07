# Issue #345 — plan for slices F3 (remove Qualité / Labo) and F2 (one Compétences page)

Base: `origin/main` 5439e17. Worktree: `/home/user/fyj-wt/fyj-345p`. Author: plan agent, 2026-12-07.
All paths below are relative to the repository root; frontend paths are under `frontend/src/`.

## Shared part

### Issues and slices covered

- #345 F3 — "Qualité and Labo removed from the app UI." Extended by the owner: remove the
  self-monitoring alerts card and the `/design` developer page too.
- #345 F2 — "One 'Compétences' page merging Statistiques: top skills of relevant offers
  (have / lack), rejection reasons in French; no 60-row list."
- Not covered here: F1a/F4 (Recherches page, durations, `pipelineStages.ts`, `TodayCard.tsx`),
  F5 (`minWidth` on `<main>`), F6 (wizard, backend `app_settings`) are implemented at the same
  time in another worktree. F1b (Dashboard slim) waits for #344.

### Owner answers used (2026-12-07, chat, quoted)

- Review: **"Per push (Recommended)"** — F3 is Medium (deletion only, no API change), F2 is Medium.
- F3: **"UI only, keep APIs (Recommended)"** — keep the backend `/api/lab`, `quality`,
  `calibration` and `ops` routes; remove the pages, menu entries, routes, translations and
  frontend API helpers.
- F3: **"Remove self-monitoring alerts card"** — `OpsAlerts` is deleted, not moved elsewhere.
- F3: **"Remove /design dev page"** — remove the route, the page and its tests and keys.
- F3: **"Close #295"** — the orchestrator closes #295 (Quality-page disagreement browser);
  this plan only records it. Nothing in the code changes for it.
- F2: **"Short version (Recommended)"** — one "Compétences" page:
  - top 10 skills of relevant offers, each marked "vous l'avez" / "à acquérir";
  - top 5 skills to acquire;
  - the latest search's rejection reasons in French (unknown codes get a French fallback, not
    title-cased English);
  - dropped: tools list, rings, score distribution, title categories, the 60-row market list and
    the co-occurrence panel, the 30/90/180/365-day buttons (fixed at 90 days);
  - `/stats` redirects to `/skills`; `Stats.tsx` is deleted.
- F2 placement: **"Main menu (Recommended)"** — Compétences sits with Tableau de bord, Offres and
  Profil, not under Avancé.
- F2 contract: "Prefer no API change (slice in the frontend); if an API param must change, flag it
  as a contract change." **Result: no API change is needed** (see F2 › Proposed solution).

### Implementation order and commits

**Rebase first.** Before implementing, run `git fetch origin` and rebase onto the current
`origin/main` (or recreate the worktree from it). The other #345 slices and #344 may have landed.

| # | Commit | Slice | Type |
|---|---|---|---|
| 1 | `refactor(frontend): move the skill-graph client to api/skills.ts` | F3 prerequisite | refactor, no behavior change |
| 2 | `feat(frontend): remove the Qualité, Labo and design pages` | F3 | deletion + docs notes |
| 3 | `feat(frontend): merge Statistiques into one Compétences page` | F2 (`Closes #345` only if the orchestrator says F2 is the last slice; otherwise `Refs #345`) | feature |

Why commit 1 is separate: CLAUDE.md §11.5 forbids mixing a refactor with a behavior change.
Moving `getSkillGraph` and its types out of `api/lab.ts` is a pure move: the existing
`Skills.test.tsx` passes unchanged. After the move, `api/lab.ts` holds only lab code, so commit 2
can delete the whole file.

F3 goes before F2 because both edit `Sidebar.tsx` (the `ADVANCED` set, line 106), `App.tsx`,
`test/axe.test.tsx`, `i18n/__tests__/pseudoLocale.test.tsx` and `translation.json`. Doing F3
first makes F2's diff on those files small.

### Files touched by both slices

| File | F3 | F2 |
|---|---|---|
| `frontend/src/App.tsx` | remove `Lab`, `Quality`, `DesignSystem` imports and routes | remove `Stats` import; `/stats` → `<Navigate to="/skills" replace />` |
| `frontend/src/components/Sidebar.tsx` | remove the `/quality` item and its `ADVANCED` entry | remove the `/stats` item; take `/skills` out of `ADVANCED` |
| `frontend/src/components/__tests__/Sidebar.test.tsx` | new test: no Qualité link | update `/stats` test; new test: Compétences in main menu |
| `frontend/src/locales/fr/translation.json` | remove `lab.*`, `quality.*`, `design.*`, `app.nav.quality` | remove `stats.*`, `app.nav.stats`, some `skills.*`; add keys |
| `frontend/src/test/apiFixtures.ts` | remove lab/quality fixtures and routes | none |
| `frontend/src/test/axe.test.tsx` | drop `/quality` from `PAGES` | drop `/stats` from `PAGES` |
| `frontend/src/i18n/__tests__/pseudoLocale.test.tsx` | drop `/lab`, `/quality`, `/design` (PAGES) and their `EMPTY` entries | drop `/stats` from `PAGES` |
| `frontend/src/test/routes.test.tsx` (new) | removed routes render no page | `/stats` lands on Compétences |
| `docs/reference.md` (frontend route table, line 251-261) | remove the `/lab` row | remove `/stats`, rewrite `/skills` |

### Expected conflict points with work done at the same time

- **Other #345 slices (other worktree):**
  - `App.tsx`: F5 changes the `<main>` style (line 34). Our hunks are the imports (lines 9, 12-15)
    and the routes (lines 42-48). They are separate hunks; if git still conflicts, keep both.
  - `translation.json`: F4/F1a edit the `pipeline.*`, `pipelineStages.*` and `dashboard.*` groups.
    We delete whole other groups (`lab` 561-701, `quality` 702-987, `design` 1180-1237, `stats`
    475-504) and edit `skills`, `rejectionReasons`, `app.nav`. Conflicts are possible only next to
    group boundaries (for example the `"pipeline": {` line right after `quality`). Resolve by
    keeping their edits and our deletions, then run `npm run i18n:check`.
  - `Sidebar.tsx`: none of the other slices is planned to touch it, but F1a ("live funnel moved to
    Avancé › Recherches") might; `/pipeline` stays in `ADVANCED` in our plan, so keep both.
- **#344 (Paramètres):** its plan (`docs/automation/plans/issue-344-plan.md`) edits
  `test/apiFixtures.ts` (around the `resolveFixture` routes, line ~213), `test/axe.test.tsx`
  (the axios mock, lines 16-23), `translation.json` (`settings.*`), `api/journal.ts` and
  `components/settings/EraseCard.tsx`. We do not touch `EraseCard.tsx`, `journal.ts` or
  `settings.*`. Possible textual conflicts: the `resolveFixture` route list and the `axe.test.tsx`
  header. Resolve by keeping both sides.
- After any conflict resolution: `npm run lint`, `npx tsc -b`, `npm test`, `npm run i18n:check`.

### Checks for every commit (run in `frontend/`)

`npm run lint` · `npx tsc -b` · `npm test` · `npm run i18n:check` · `npx vite build`.
Python: no Python test reads the deleted keys or pages (checked: `tests/test_source_selection.py:129`
reads `sourceStatus.reason`, `tests/test_privacy_learning.py:91` reads `settings.learning`). Run
`python -m pytest tests/test_source_selection.py tests/test_privacy_learning.py -q` once after
the `translation.json` edits, as a guard. `scripts/compare_failures.py --run` is not needed: no
Python code changes.

Baseline on 5439e17 (recorded while planning):

```
$ cd frontend && npm run -s i18n:check
fr: 1094 keys, 0 unused (scanned src)
i18n check passed
$ npx vitest run src/pages/__tests__/Skills.test.tsx src/components/__tests__/Sidebar.test.tsx src/utils/__tests__/rejectionLabels.test.ts
 Test Files  3 passed (3)
      Tests  9 passed (9)
```

---

## F3 — Remove Qualité, Labo, the alerts card and the /design page from the UI

### Problem statement

The Qualité page (`/quality`, under Avancé) and the Labo view (`/lab`, embedded in Qualité behind
a switch, with no menu entry) are developer tools: terminal commands, dataset import, blind
labelling, evaluation runs. The `/design` page is a developer showcase of UI primitives. None of
them belong in the user-facing app (#345 F3).

### Evidence (commands + output)

```
$ grep -n "quality\|lab\|design" frontend/src/App.tsx frontend/src/components/Sidebar.tsx
App.tsx:13  import Lab from './pages/Lab'
App.tsx:14  import Quality from './pages/Quality'
App.tsx:15  import DesignSystem from './pages/DesignSystem'
App.tsx:45  <Route path="/quality" element={<Quality />} />
App.tsx:46  <Route path="/lab" element={<Lab />} />
App.tsx:48  <Route path="/design" element={<DesignSystem />} />
Sidebar.tsx:73  to: '/quality', label: 'quality',
Sidebar.tsx:106 const ADVANCED = new Set(['/pipeline', '/stats', '/skills', '/quality'])

$ wc -l frontend/src/pages/{Quality,Lab,Calibration,OpsAlerts,FtCoverage,ExtractorAgreement,DesignSystem}.tsx
 327 Quality.tsx  318 Lab.tsx  296 Calibration.tsx  72 OpsAlerts.tsx  39 FtCoverage.tsx
  59 ExtractorAgreement.tsx  190 DesignSystem.tsx   (1,301 total)
```

`Quality.tsx:15-19` imports `Lab`, `Calibration`, `FtCoverage`, `ExtractorAgreement` and
`OpsAlerts`. A usage search (grep of every exported symbol of `api/lab.ts`, `api/quality.ts` and
`utils/promotionCommand.ts` over `frontend/src`) shows that outside these seven pages and their
tests, only `getSkillGraph` and the `Skill*` types (used by `pages/Skills.tsx`) and the fixtures in
`test/apiFixtures.ts` use them. No other page links to `/quality`, `/lab` or `/design`.
Translation groups: `lab.*` 97 keys, `quality.*` 206, `design.*` 48. None of them is used outside
the seven pages (grep for `quality.`, `lab.`, `design.` key literals outside those files: no hits).

### Root cause

Not a defect: these pages were built for the developer and owner during 2.0 work (ADR 0011
lab, ADR 0019/0021 calibration, ADR 0025 alerts) and were left in the user app.

### Classification & severity

UI/UX, P2. Deletion only. No contract change: backend routes stay (owner decision).

### Proposed solution

Delete the pages and everything only they use in the frontend: page files, frontend API helpers,
`promotionCommand`, translation keys, fixtures and tests. Keep every backend route
(`/api/lab/*`, `/api/quality/*` including calibration, alerts, ft-coverage and
extractor-agreement) unchanged: `/api/lab/*` is the lab agent's interface (ADR 0011) and
strategy promotion stays a CLI action (#286). `getSkillGraph` is kept by moving it to
`api/skills.ts` first (commit 1).

The removed routes get **no redirect**: there is no catch-all route in `App.tsx` today, so an old
bookmark to `/quality`, `/lab` or `/design` shows the sidebar and an empty main area, like any other
unknown URL. The owner said "remove routes"; a catch-all is out of scope (see follow-ups).

### Files/components affected

Commit 1 (move):
- new `frontend/src/api/skills.ts` — `SkillNode`, `SkillEdge`, `SkillGap`, `SkillGraph`,
  `getSkillGraph` moved verbatim from `api/lab.ts:3-15`, with the same section comment.
- `frontend/src/api/lab.ts` — those lines removed.
- `frontend/src/api/client.ts` — add `export * from './skills'`.

Commit 2 (F3). Deleted:
- `frontend/src/pages/Quality.tsx`, `Lab.tsx`, `Calibration.tsx`, `OpsAlerts.tsx`,
  `FtCoverage.tsx`, `ExtractorAgreement.tsx`, `DesignSystem.tsx`
- `frontend/src/api/lab.ts`, `frontend/src/api/quality.ts`
- `frontend/src/utils/promotionCommand.ts`
- tests: `frontend/src/pages/__tests__/Quality.test.tsx`, `Lab.test.tsx`, `Calibration.test.tsx`,
  `OpsAlerts.test.tsx`, `FtCoverage.test.tsx`, `ExtractorAgreement.test.tsx`, `DesignSystem.test.tsx`

Changed:
- `frontend/src/App.tsx`, `components/Sidebar.tsx`, `api/client.ts` (drop `./lab`, `./quality`),
  `utils/index.ts` (drop the two `promotionCommand` lines), `theme/contrast.ts` (line 1 comment:
  "shared by the contrast test and the /design page" → "used by the contrast test"),
  `locales/fr/translation.json`, `test/apiFixtures.ts`, `test/axe.test.tsx`,
  `i18n/__tests__/pseudoLocale.test.tsx`, `components/__tests__/Sidebar.test.tsx`
- new `frontend/src/test/routes.test.tsx`
- docs (notes, not rewrites): `docs/architecture.md:319-328`, `docs/reference.md:260`,
  `docs/development.md:620,670`, `docs/lab/preregistered/README.md:4,101`, ADR 0011, 0019, 0021, 0025.

Kept on purpose: `theme/contrast.ts` (its test `theme/__tests__/contrast.test.ts` checks the
theme tokens); `components/settings/EraseCard.tsx` and the `settings.erase.*` /
`settings.deleteAll.*` strings that mention calibration and the lab (the erase backend still
handles them; #344 E4 redoes that card); the components shown on `/design` (`Stepper`, `Switch`,
`ProgressBar`, …) — remove nothing from `components/`, even if one becomes unused (report it).

### Required changes

1. Commit 1: as listed above. `api/lab.ts` keeps its `// ---- Evaluation runs and experiment lab`
   section and `import { api } from './http'`.
2. `App.tsx`: delete the imports of `Lab`, `Quality`, `DesignSystem` (lines 13-15) and the
   routes `/quality`, `/lab`, `/design` (lines 45, 46, 48).
3. `Sidebar.tsx`: delete the `/quality` entry of `NAV_ITEMS` (lines 72-80) and `'/quality'` from
   `ADVANCED` (line 106).
4. `api/client.ts`: delete `export * from './lab'` and `export * from './quality'`.
5. `utils/index.ts`: delete `export { promotionCommand } …` and `export type { PromotionPlaceholders } …`.
6. `translation.json`: delete the whole `lab` group (lines 561-701), the whole `quality` group
   (702-987), the whole `design` group (1180-1237) and `app.nav.quality`. Exact keys removed:
   every key under `lab.*` (97), `quality.*` (206), `design.*` (48), plus `app.nav.quality` —
   352 keys. No key is added. After the edit `npm run i18n:check` must report 0 unused and 352
   keys fewer than its base (absolute counts move as other slices land; 0 unused is the check).
7. `test/apiFixtures.ts`: delete the fixtures `evalRuns`, `labExperiments`, `labMemory`,
   `activeStrategy`, `selfCheck`, `qualitySummary`, `qualityHealth`, `qualityJobs` (lines
   139-197), their type imports (`ActiveStrategy`, `EvalRunSummary`, `LabExperiment`,
   `LabMemoryItem`, `SelfCheckResponse`, `QualityHealth`, `QualityJob`, `QualitySummary`) and every
   `/lab/*` and `/quality/*` route in `resolveFixture` (lines 231-242). Keep `skillGraph`,
   `jobStats` and their routes.
8. `test/axe.test.tsx:41`: remove `'/quality'` from `PAGES`.
9. `i18n/__tests__/pseudoLocale.test.tsx`: remove `'/lab'`, `'/quality'`, `'/design'` from
   `PAGES` (line 92) and the `/lab/*`, `/quality/*` entries of `EMPTY` (lines 25-29).
10. Docs notes (short, dated "2026-12, #345"; do not rewrite ADR decisions):
    - `docs/architecture.md:319,324`: replace "**Lab** page" / "**Quality** page" with
      "no UI page since #345; read by the lab agent and the CLI" (lab) and "no UI page since #345"
      (quality).
    - `docs/reference.md:260`: delete the `/lab` row.
    - `docs/development.md:620` "the Lab page and `GET /api/lab/*` read it" → "`GET /api/lab/*`
      reads it"; `:670` "The run's `stats.active_strategy` and the Lab page say" → "The run's
      `stats.active_strategy`, `python -m src.lab status` and `GET /api/lab/active-strategy` say".
    - `docs/lab/preregistered/README.md:4,101`: append "(the Quality page was removed from the
      app in #345; the calibration API stays)" once, at the first mention; at line 101 drop
      "Quality page, ".
    - ADR 0011, 0019, 0021, 0025: add one line under the status line, e.g.
      "Note (2026-12, #345): the Lab/Quality pages, the calibration screen and the alerts card were
      removed from the app UI; the API routes stay." For ADR 0011 add: "the approval tier is shown
      by `python -m src.lab status` and `GET /api/lab/active-strategy`." For ADR 0021: "Quality ›
      Calibration is no longer in the app; labels come from `python -m src.evaluation
      annotate-import` or the calibration API." For ADR 0025: "alerts are still recorded and
      served by `GET /api/quality/alerts` but no screen shows them."
    - Not edited: `docs/design/learning-architecture-decisions.md` (historical design record).

### Tests to add or modify

Removed (whole files, the code they cover is deleted): `Quality.test.tsx`, `Lab.test.tsx`,
`Calibration.test.tsx`, `OpsAlerts.test.tsx`, `FtCoverage.test.tsx`, `ExtractorAgreement.test.tsx`,
`DesignSystem.test.tsx`. `promotionCommand` is covered only inside `Quality.test.tsx` and goes
with it. This removes tests of deleted code only; it is not weakening a test of kept code.

Added (each fails on 5439e17, passes after commit 2):
- `components/__tests__/Sidebar.test.tsx` — `it('has no Qualité entry, even with Avancé open')`:
  open Avancé, assert `queryByRole('link', { name: 'Qualité' })` is null.
- new `test/routes.test.tsx` (same axios mock and `FakeEventSource` as `test/axe.test.tsx`,
  rendering `<App />` in a `MemoryRouter`) — `it.each(['/quality', '/lab', '/design'])('%s
  shows no developer page')`: after settling, `queryByRole('heading', { level: 1 })` is null
  (each of the three pages renders an `<h1>` today: assert it on the base before the fix).

Modified: `axe.test.tsx`, `pseudoLocale.test.tsx` (route lists), `apiFixtures.ts` (fixtures),
as in Required changes. Unchanged and must pass: `Skills.test.tsx` (after commit 1 its import
`type { SkillGraph } from '../../api/client'` still resolves), `theme/__tests__/contrast.test.ts`,
`pages/__tests__/NoAiControls.test.ts` (it asserts `app.length > 20` source files; still true).

### Migration / compatibility

No backend, DB or API change. The backend routes keep working for the lab agent and CLI. A
user with a bookmark to `/quality`, `/lab` or `/design` gets an empty main area (no crash).
Translations are bundled with the frontend build, so nothing to migrate.

### Regression risks

- **Lost features (accepted by the owner):** in-app blind labelling (calibration), the evaluation
  and self-check buttons, the lab read-only view (approval tier `exploratory_only` /
  `unrecorded` was visible there — still shown by `python -m src.lab status` and the API), and the
  self-monitoring alerts (still recorded, no screen shows them). The docs notes above say so.
- A kept file importing a deleted symbol → caught by `npx tsc -b`.
- A deleted key still used → `i18n:check` only finds *unused* keys, not missing ones; missing
  keys show as raw key text. Mitigation: the grep in Evidence (no use outside the deleted pages)
  and `pseudoLocale.test.tsx`, which renders every remaining page.
- Size: ~2,000 deleted non-test lines over ~25 files exceeds the CLAUDE.md §11.8 "~400 lines /
  ~10 files" stop threshold; the owner accepted it as a Medium deletion-only slice. Almost all of
  it is whole-file or whole-group deletion.

Non-test line estimate: commit 1 ≈ +15 / −13. Commit 2 ≈ −2,030 (pages 1,301; `translation.json`
≈ 486; `api/quality.ts` 108; `api/lab.ts` ≈ 73; `promotionCommand.ts` 17; App/Sidebar/client/utils
≈ 21; contrast comment 1), docs ≈ +15 / −8.

### Acceptance criteria

- Sidebar (folded and open) has no "Qualité"; no menu entry leads to Labo or `/design`.
- `/quality`, `/lab`, `/design` render no page.
- `frontend/src/pages/` has none of the seven files; `api/lab.ts`, `api/quality.ts`,
  `utils/promotionCommand.ts` are gone; `getSkillGraph` lives in `api/skills.ts` and Compétences
  still loads.
- Backend routes unchanged (`git diff` touches no file under `src/`).
- `npm run lint`, `npx tsc -b`, `npm test`, `npm run i18n:check`, `npx vite build` pass.

### Out of scope / follow-ups

- #295 (disagreement browser on the Quality page) — the orchestrator closes it (owner: "Close #295").
- Catch-all route for unknown URLs (redirect to `/`) — propose an issue.
- Stale comment `api/journal.ts:128` ("`strata` is for the Quality page only", with no
  interface after it) — docs drift, propose an issue; not touched here.
- Components possibly left unused after `/design` goes — report, do not delete.
- Erase card wording about calibration/lab — #344 E4.

---

## F2 — Merge Statistiques into one Compétences page

### Problem statement

Statistiques (`/stats`) and Compétences (`/skills`) answer the same question ("what does the
market ask for, and what do I lack?"). Compétences lists up to ~60 rows ("Ce que demande le
marché") with a co-occurrence panel. Statistiques shows rings, tools, score tiers and title
categories that the user does not act on. Unknown rejection codes appear in English.

### Evidence (commands + output)

- `pages/Stats.tsx` (149 lines) reads `GET /api/jobs/stats` (latest run): two rings, top 5
  skills, top 5 tools, score tiers, rejection reasons, title categories.
- `pages/Skills.tsx` (133 lines) reads `GET /api/skills/graph?days=N`: up to 8 gaps, the market
  list (`graph.nodes`, up to `max_nodes=60`, `src/skillgraph/graph.py:60`) with a co-occurrence
  panel, a limits card and 30/90/180/365-day buttons.
- `src/skillgraph/graph.py:113-117`: `nodes` are already sorted by relevant demand, then demand
  (`key=lambda s: (-rel_demand[s], -demand[s], s)`), and each carries `owned`. `gaps` (line 140)
  are unowned skills with `rel_demand >= min_support`, sorted by relevant demand, at most 15.
- `src/api/routes/jobs.py:813`: `COALESCE(rejection_detail, 'unknown')`; stages `filter`,
  `requirements_gate` (normalised to the first reason's `type`, jobs.py:135-151) and
  `llm_eligibility` (`src/ai/eligibility.py:547`, free-form detail). So `unknown` and other
  unlisted codes reach the UI.
- `utils/rejectionLabels.ts:25-31` falls back to title case:
  `rejectionReasonLabel('some_new_reason') === 'Some New Reason'` (asserted by
  `utils/__tests__/rejectionLabels.test.ts`, "falls back to a generic title-cased rendering").
- `Stats.tsx` keys list rows by the display label (`key={item.name}`); two codes with the same
  label (for example two unknown codes once both map to the French fallback, or the same code from
  two stages) would collide. The new page groups rows by label (see Required changes).

### Root cause

Two pages grew from two features (Stats from Phase 4, Skills from the skill graph) and were
never merged; the rejection label fallback was written before the app became French-only (#341).

### Classification & severity

UI/UX (merge) + small bug (English fallback). P2. No contract change.

### Proposed solution

Keep `/skills` (`pages/Skills.tsx`) as the single page; delete `Stats.tsx`; redirect `/stats`.
Everything comes from the two existing endpoints, sliced in the frontend — **no API change**:

- **Top 10 skills** — `graph.nodes.filter(n => n.relevant_demand > 0).slice(0, 10)` from
  `GET /api/skills/graph?days=90` (already ranked by relevant demand). Each row: skill name, a
  chip "vous l’avez" (`tone="success"`, `n.owned`) or "à acquérir" (`tone="warning"`), the share
  of relevant offers (existing `skills.shareOfRelevant`) and the existing `Bar`. The
  `relevant_demand > 0` filter keeps owned-but-unasked skills (the backend adds every owned skill
  that appears in any job, `graph.py:115`) out of the top list.
- **Top 5 to acquire** — `graph.gaps.slice(0, 5)` rendered with the existing `GapCard`
  (unchanged; it shows the evidence sentence and example titles).
- **Why offers were set aside (latest search)** — `GET /api/jobs/stats` `rejections`, labelled
  by `rejectionReasonLabel`, grouped by label (counts summed), sorted by count, each with
  "{count} ({percent} %)" of the total. Unknown codes → "Autre motif". Rows of stage
  `llm_eligibility` (free-form detail) are labelled by stage instead:
  `rejectionReasons.llm_eligibility` = "Jugée non éligible par l’IA locale" (round 1, F4).
- **Limits** card kept (3 lines, existing keys): it says what the numbers can and cannot mean.
- Fixed window: `const WINDOW_DAYS = 90`, query key `['skill-graph', WINDOW_DAYS]`.
- When no node has `relevant_demand > 0`, the top-skills card shows
  `<EmptyState message={t('skills.topEmpty')} />` (round 1, F1). The rejections card and the
  limits card render outside the `data && nodes.length > 0` block: they show while the graph
  loads, is empty or fails.
- The rejections card loads independently: a failing `/jobs/stats` shows its own message in that
  card; a failing `/skills/graph` shows the existing `skills.unavailable` for the skills cards.

### Files/components affected

Deleted: `frontend/src/pages/Stats.tsx`.
Changed: `pages/Skills.tsx`, `App.tsx`, `components/Sidebar.tsx`, `utils/rejectionLabels.ts`,
`locales/fr/translation.json`; tests `pages/__tests__/Skills.test.tsx`,
`utils/__tests__/rejectionLabels.test.ts`, `components/__tests__/Sidebar.test.tsx`,
`test/routes.test.tsx`, `test/axe.test.tsx`, `i18n/__tests__/pseudoLocale.test.tsx`;
docs `docs/reference.md:257,259`, `docs/architecture.md:132`, `README.md:342`.
Unchanged: `api/core.ts` (`JobStats` and its facet types mirror the backend response and stay,
even though the UI now reads only `rejections`), `components/Ring.tsx` (still used by `Jobs.tsx`),
`test/apiFixtures.ts` (`jobStats` and `skillGraph` already exist).

### Required changes

1. `pages/Skills.tsx`:
   - remove `WINDOWS`, `pill`, the `useState` window state, the window buttons and the exported
     `SkillList` (market list + co-occurrence panel);
   - add exported presentational `TopSkills({ nodes }: { nodes: SkillNode[] })` (rules above);
   - add exported presentational `RejectionReasons({ rejections }: { rejections: RejectionFacet[] })`:
     builds `Map<label, count>` with `rejectionReasonLabel(r.detail)`, sorts by count desc, renders
     a list (`key` = label) with `skills.rejections.count`; empty → `skills.rejections.empty`;
   - page: title, intro, the existing `skills.relevantOf` line, cards in this order: top skills
     (`skills.top`, subtitle `skills.relevantDefinition`), to acquire (`skills.opportunities`,
     `gaps.slice(0, 5)`, empty → `skills.noGaps`), rejections (`skills.rejections.title`, subtitle
     `skills.rejections.subtitle`), limits. The rejections card queries
     `['job-stats']` / `getJobStats` (`staleTime: 30_000`, as Stats did).
2. `utils/rejectionLabels.ts`: the fallback returns `i18n.t('rejectionReasons.other')`; update the
   doc comment ("render the Compétences page's rejection list"; unknown codes get "Autre motif").
3. `App.tsx`: delete `import Stats`; route `/stats` → `<Navigate to="/skills" replace />`
   (`Navigate` is already imported).
4. `Sidebar.tsx`: delete the `/stats` entry of `NAV_ITEMS` (lines 51-60); `ADVANCED` becomes
   `new Set(['/pipeline'])`. The `/skills` entry stays where it is in `NAV_ITEMS` (after Profil),
   so the main menu reads: Tableau de bord, Offres, À vérifier, Profil, Compétences, Paramètres;
   Avancé › Recherches.
5. `translation.json` — exact keys:
   - **Removed** (35): all 26 `stats.*` keys (`stats.title`, `subtitle`, `notEnoughData`,
     `noDataYet`, `noDataYetDot`, `mentions`, `countPercent`, `latestRun`, `tierRanges.*` (5),
     `scoreDistribution`, `noScoredRun`, `rejections`, `noRejections`, `titleCategories`,
     `titleCategoriesSubtitle`, `apiError`, `topSkill`, `topSkillCaps`, `topTool`, `topToolCaps`,
     `topSkills`, `topTools`); `app.nav.stats`; `skills.days`, `skills.market`, `skills.yours`,
     `skills.counts`, `skills.oftenAskedWith`, `skills.selectSkill`, `skills.noPairing`,
     `skills.pairJobs` (8 `skills.*` keys). Total removed: 26 + 1 + 8 = 35 keys.
   - **Added** (9): `skills.top` = "Les compétences les plus demandées"; `skills.have` =
     "vous l’avez"; `skills.toAcquire` = "à acquérir"; `skills.rejections.title` = "Pourquoi des
     offres ont été écartées"; `skills.rejections.subtitle` = "Dernière recherche";
     `skills.rejections.empty` = "Aucune offre écartée lors de la dernière recherche.";
     `skills.rejections.unavailable` = "Les motifs de rejet sont indisponibles.";
     `skills.rejections.count` = "{count, number} ({percent} %)"; and
     `rejectionReasons.other` = "Autre motif"; `skills.topEmpty` = "Aucune offre pertinente sur
     les 90 derniers jours pour l’instant." (round 1, F1); `rejectionReasons.llm_eligibility` =
     "Jugée non éligible par l’IA locale" (round 1, F4). Net: −35 / +11 relative to the F3 result;
     the check is `i18n:check` with 0 unused.
   - **Value changed** (2): `skills.intro` → "Les compétences demandées par les offres qui vous
     correspondent sur les 90 derniers jours — celles que vous avez et celles à acquérir — et
     pourquoi la dernière recherche a écarté des offres."; `skills.opportunities` → "À acquérir en
     priorité".
   - Kept as is: `skills.title`, `relevantOf`, `unavailable`, `empty`, `relevantDefinition`,
     `gapWhy`, `gapAlongside`, `limitation.*`, `noGaps`, `limits`, `shareOfRelevant`, `examples`,
     `app.nav.skills` ("Compétences").
6. Docs: `docs/reference.md:257` replace the `/stats` row with "`/stats` | — | Redirects to
   `/skills`"; `:259` `/skills` → "Top 10 skills of relevant offers (have / to acquire), top 5 to
   acquire, latest search's rejection reasons"; `docs/architecture.md:132` "the requirements gate
   and Stats page use" → "the requirements gate and `GET /api/jobs/stats` use"; `README.md:342`
   "the Stats page groupings" → "the title categories of `GET /api/jobs/stats`".

### Tests to add or modify

All in `frontend/src`. "Fails before" = fails on the F3 result, passes after commit 3.

- `pages/__tests__/Skills.test.tsx` (rewritten):
  - keep `it('shows a gap with its evidence')` unchanged (passes before and after);
  - remove `it('marks owned skills and lists related skills on selection')` — `SkillList` is
    deleted by owner decision;
  - add `it('shows an empty state when no relevant offer asks for a skill')`: `TopSkills` with
    nodes all at `relevant_demand: 0` shows `skills.topEmpty` (round 1, F1);
  - add `it('lists at most 10 asked-for skills, each marked have or to acquire')`: 12 nodes, one
    owned with `relevant_demand: 0`; asserts 10 rows, the zero-demand owned skill absent, "vous
    l’avez" on owned rows, "à acquérir" on the others — fails before (`TopSkills` missing);
  - add `it('groups rejection reasons by French label, unknown codes as "Autre motif"')`:
    `[{location, 200}, {unknown, 3}, {some_new_reason, 2}, {location (other stage), 5}]` → rows
    "Lieu" 205 and "Autre motif" 5; no text matching `/Unknown|Some New Reason/` — fails before;
  - add a page test (axios mocked as in `JobsListStatus.test.tsx`): `/skills/graph` answers with
    7 gaps (round 1, F2); renders `<Skills />`, asserts no button named `/jours/`, exactly 5 gap
    cards (the old page shows 7), and that the graph was requested with
    `days: 90` — fails before (window buttons exist).
- `utils/__tests__/rejectionLabels.test.ts`: change the fallback test to
  `it('falls back to "Autre motif" for an unknown code')`, asserting
  `rejectionReasonLabel('some_new_reason')` and `rejectionReasonLabel('unknown')` both equal
  "Autre motif" — fails before ("Some New Reason"). This replaces a test of the behavior the
  owner changed; the known-code tests stay.
- `components/__tests__/Sidebar.test.tsx`:
  - add `it('shows Compétences in the main menu and no Statistiques')`: folded sidebar has link
    "Compétences", no link "Statistiques" — fails before (Compétences is under Avancé);
  - change `it('stays open on an advanced page')` from `/stats` / "Statistiques" to `/pipeline` /
    "Recherches" (the old target no longer exists).
- `test/routes.test.tsx`: add `it('redirects /stats to Compétences')` — heading level 1
  "Compétences" — fails before (Stats renders "Statistiques").
- `test/axe.test.tsx`: drop `'/stats'` from `PAGES` (`/skills` stays and covers the new page).
- `i18n/__tests__/pseudoLocale.test.tsx`: drop `'/stats'` from `PAGES`; keep the `/jobs/stats`
  `EMPTY` entry (Compétences reads it now). Data mode uses `jobStats` codes `location` and
  `experience`, both translated.

### Migration / compatibility

No API, DB or config change. `/stats` bookmarks redirect. `getJobStats`/`JobStats` stay in the
client because they mirror `JobStatsOut`; the backend keeps computing skills, tools, tiers and
categories (now unused by the UI) — trimming the endpoint would be a contract change and is not
proposed.

### Regression risks

- Two queries on one page: an error in one must not blank the other (tested by the page test
  with a failing `/jobs/stats` if cheap; at minimum covered by `pseudoLocale` error mode, which
  checks the messages are translated).
- Skill content quality still depends on the Offres issue (C2): dev offers that slipped through
  will still show up in "relevant" skills. Out of scope per the issue.
- `rejectionReasons.other` must not collide with a real code: no backend code is `other`
  (`_FILTER_CHECKS`, `HardRejectionReason.type`); a future `other` code would also read
  "Autre motif", which is acceptable.
- Main menu grows by one entry (Compétences) and loses none; Avancé keeps only Recherches.

Non-test line estimate: `Skills.tsx` ≈ +60 / −75; `Stats.tsx` −149; `translation.json` ≈ +12 / −43;
`App.tsx` +1 / −2; `Sidebar.tsx` −11; `rejectionLabels.ts` +2 / −4; docs ≈ +4 / −4.
About 80 added and 290 deleted.

### Acceptance criteria

- One "Compétences" page in the main menu; no "Statistiques" anywhere; `/stats` redirects to it.
- It shows at most 10 asked-for skills with "vous l’avez" / "à acquérir", at most 5 skills to
  acquire, and the latest search's rejection reasons in French (unknown codes: "Autre motif").
- No window buttons (fixed 90 days), no 60-row list, no co-occurrence panel, no tools, rings,
  score tiers or title categories.
- No API change (`git diff` touches nothing under `src/`).
- `npm run lint`, `npx tsc -b`, `npm test`, `npm run i18n:check`, `npx vite build` pass.

### Out of scope / follow-ups

- Trimming `GET /api/jobs/stats` (tools, tiers, categories now unused by the UI) — a contract
  change; propose an issue only if the owner wants it.
- Skill relevance quality (dev offers counted as relevant) — Offres issue C2.
- Dashboard slim (F1b) — after #344.

## Red Team verdict — round 1 (plan)

- Verdict: APPROVE (size medium) · PLAN_SHA256 e0ec2f25d4e1bd5288cac986acb2160a62dde6a7f4f86253e80242240170dfcf · base 5439e17 · F3 slice: no findings
- F1 · completion · medium — F2: TopSkills with no `relevant_demand > 0` node renders empty; add `skills.topEmpty` empty state; rejections and limits cards render outside the `data && nodes.length > 0` block.
- F2 · completion · medium — F2: the "at most 5 gaps" test passes on old code (fixtures have 1 gap); mock 7 gaps and assert exactly 5.
- F3 · completion · low — absolute key counts change after rebasing onto the other #345 slices; state counts relative to the base; routes tests may go in App.test.tsx if it exists.
- F4 · completion · low — llm_eligibility rejections all land in "Autre motif"; accept as a limit or label by stage.
Medium/low findings do not block (size medium); addressed during implementation and answered in "Dispositions — round 1".

## Dispositions — round 1

F1: accepted — fixed in F2 › Proposed solution (`skills.topEmpty` empty state; rejections and limits cards outside the graph block), Required changes 5, Tests.
F2: accepted — fixed in F2 › Tests (page test mocks 7 gaps, asserts exactly 5 gap cards).
F3: accepted in part — key counts restated relative to the base in F3 › Required changes 6 and F2 › Required changes 5 (0 unused is the check). Routes tests stay in a new `test/routes.test.tsx`, not `App.test.tsx`: `App.test.tsx` mocks axios with one onboarding-shaped answer for every URL, so real pages (Skills at `/stats`) would get malformed data; the new file uses `resolveFixture` like `axe.test.tsx`.
F4: accepted — fixed in F2 › Proposed solution and Required changes 5 (`llm_eligibility` rows labelled by stage, `rejectionReasons.llm_eligibility`).
