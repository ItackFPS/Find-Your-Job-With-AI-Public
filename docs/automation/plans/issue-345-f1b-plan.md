# Issue #345 — plan for slice F1b (Dashboard slim-down, live run view moved to Recherches)

Base: `origin/main` c1dfa9a. Worktree: `/home/user/fyj-wt/fyj-345b`. Author: plan agent, 2026-12-07.
All paths are relative to the repository root. Frontend paths are under `frontend/src/` unless written
in full. Line numbers are for c1dfa9a.

## Shared part

### Issues and slices covered

- #345 F1b, the last slice of #345. It closes the issue (`Closes #345`).
  - Issue text, F1: "Dashboard = Today card (new offers, top 5–10, next run, one-line source health) +
    one 'Lancer la recherche' button; live funnel moved to Avancé › Recherches; no negative or impossible
    counts."
  - Issue acceptance: "Dashboard fits one screen at 1280×800; all counts consistent with the run.
    Frontend tests updated; build, lint, i18n green."
- Already on `main` for #345. This plan does not redo them:
  - F6 3db7cd5, F5 1aa416d, F3 45a6d9c, F2 2b8cda9.
  - F4 9283e97: `formatDuration`, interrupted runs on Recherches, no ids. Its `runErrorText` is reused here.
  - F1a a2ec782: carried offers in the counts; the TodayCard counts failed and partial sources, uses
    friendly names and links to `/pipeline`. The Dashboard `BySourceTable` got `sourceRejected` and
    `carriedBySource`. F1a's tests move with the table (see Tests).
- Not covered: #344 (open, not on `main`). It will remove automatic runs and the TodayCard "Prochaine
  recherche" line, and it will chain the HelloWork scan after a manual search. F1b does not depend on it.
  See "Interactions".

### Owner answers used (2026-12-07, chat, quoted)

- F1 Dashboard: **"Today card + button (Recommended)"**. The Dashboard keeps:
  - the Today card: new offers, top matches, source health, and the next run as it is today;
  - "Lancer la recherche";
  - the header counts;
  - during a search, one line "Recherche en cours — <étape>" that links to Recherches (`/pipeline`).

  The tiles, stage rows, per-source and per-country tables, activity log, raw errors and model name
  leave the Dashboard.
- F1 live view: **"Dashboard's rich card (Recommended)"**. The Dashboard's detailed `CurrentRunCard`
  replaces Recherches' simpler `LiveRun` and hides the AI stages that did not run.
- HelloWork card: **"Remove it now"**. `ScannerStatusRow` and `ScannerStatusCard` leave the app now.
  Until #344, HelloWork then runs only on its daily schedule. Remove the `scannerControl` utilities and
  HelloWork scan API helpers only if they become unused. The HelloWork history on Recherches stays.
- **"finish issue 345"**: this slice closes #345.

The orchestrator also asked for:
- Recherches shows run errors through F4's `runErrorText`, so the interrupted-run error is in French.
- The live events subscription moves with the card, with exactly one subscription on Recherches.

### Implementation order and commits

**Rebase first.** Run `git fetch origin` and rebase onto the current `origin/main`. #344 may have landed;
see "Interactions".

| # | Commit | Type | `src` packages |
|---|---|---|---|
| 1 | `refactor(frontend): move the run card out of the dashboard page` | pure move, no behaviour change | frontend only |
| 2 | `feat(frontend): remove the HelloWork card from the dashboard` (body `Refs #345`) | deletion | frontend + docs |
| 3 | `feat(frontend): slim the dashboard and move the live run view to Recherches` (body `Closes #345`) | behaviour | frontend + docs |

Why three commits and not the single commit the orchestrator suggested:
- **Commit 1 is a refactor.** Commits 2 and 3 change behaviour. CLAUDE.md §11.5 forbids both in one
  commit.
  - Commit 1 moves about 270 lines verbatim. Only the import lines change.
  - It is provably neutral: every existing test passes unmodified, including `RunCounts.test.tsx`, which
    still renders the card through the Dashboard.
  - `git show --color-moved` then reviews it in seconds.
  - Without it, commit 3 shows about 270 deleted lines in `Dashboard.tsx` and the same lines added to
    `Pipeline.tsx`, mixed with the real changes.
- **Commit 2 vs commit 3.** Removing the HelloWork card (about 300 deleted lines, its tests and keys) does
  not depend on the live-view move. As its own commit, the size of commit 3 drops to about 230 changed
  non-test lines.
- **If the orchestrator wants fewer commits,** merge 2 into 3. Commit 1 must stay separate.

### Files touched by more than one commit

| File | Commits | Note |
|---|---|---|
| `pages/Dashboard.tsx` | 1, 2, 3 | 1: card removed (moved); 2: scanner block deleted; 3: render slimmed |
| `locales/fr/translation.json` | 2, 3 | 2: `dashboard.scanner.*`, `scanner.*`; 3: `pipeline.live.*`, `dashboard.noRuns`, +1 key |
| `components/CurrentRunCard.tsx` (new) | 1, 3 | 1: created by the move; 3: AI stages hidden |
| `README.md`, `docs/reference.md`, `docs/windows-installer.md` | 2, 3 | 2: "Scan now" text; 3: Dashboard and Recherches descriptions |

### Interactions with other work

- **#344 (open).**
  - Its plan (`docs/automation/plans/issue-344-plan.md`, lines 168-170, 421-490) edits the Dashboard
    frozen states, the `frozen` prop of `ScannerStatusCard` and `scannerControl`. The frozen part is
    already gone (8117781). After F1b, the card and `scannerControl` are gone as well.
  - #344's remaining Dashboard and TodayCard hunk (remove the `nextRun` line, `TodayCard.tsx:19-23, 50`)
    does not overlap with F1b, because F1b does not edit `TodayCard.tsx`.
  - **Stale line in the #344 plan.** Its regression-risk line 740 says "An interrupted or rate-limited
    HelloWork scan no longer resumes on its own. The user clicks Resume, and `scannerControl` already shows
    it." After F1b there is no Resume button. #344 must rely on its B4 chain (the next manual search
    continues the scan from its checkpoint) or on Settings › "Exécutions quotidiennes" › "Lancer
    maintenant". This is reported to the orchestrator, not changed here.
- **The two `/api/pipeline/events` subscriptions.**
  - The Dashboard keeps its own `usePipelineEvents()`. It needs the live stage for the "Recherche en
    cours — <étape>" line and the #283 quick-refetch window.
  - Recherches adds one.
  - Dashboard and Recherches are separate routes and only one is mounted at a time, so one SSE
    connection is open at a time. No layout component subscribes (`grep usePipelineEvents` → only
    `Dashboard.tsx` today).

### Checks for every commit (run in `frontend/`)

`npm run lint`, `npx tsc -b`, `npm test`, `npm run i18n:check`, `npx vite build`. No backend change, so
`python scripts/compare_failures.py --run` is not needed. Commit 3 also runs the 1280×800 check
(Appendix A).

---

## F1b — Slim the Dashboard and move the live run view to Recherches

### Problem statement

The Dashboard (`/`) shows, under the Today card:
- the HelloWork scanner card;
- the "Exécution en direct / Dernière exécution" card: 6–7 tiles, 10 stage rows including two AI stages
  that did not run, a per-source table, per-country chips, the activity log, raw English collector
  errors and the embedding model name.

The page is 1,484 px tall at 1280×800 with the standard fixtures, and 1,737 px in a worst case (see
Evidence). The issue asks for a one-screen Dashboard and for the live funnel to move to Recherches.

Recherches (`/pipeline`) shows a simpler live view, `LiveRun`. It has no stage progress, no per-source
table and no activity log, and it shows run errors raw.

### Evidence (commands + output)

1. **Height at 1280×800 on c1dfa9a.**
   - Method: built app, mocked API, headless Chromium. The script is in Appendix A.
   - Commands:
     ```
     cd frontend && npx vite build --outDir <scratch>/dist --emptyOutDir
     cd <scratch> && npx --prefix <worktree>/frontend vite preview --outDir ./dist --port 4173 --strictPort &
     node --experimental-strip-types measure.mjs <worktree>/frontend http://localhost:4173 idle|running
     ```
   - Output, standard fixtures (`resolveFixture`) before the worst-case overrides were added:
     ```
     {"scenario":"idle","scrollHeight":1484,"fits":false,...}
     {"scenario":"running","scrollHeight":1582,"fits":false,...}
     ```
   - Output, worst-case Today card (5 top matches, 2 failed sources, a suspect source, a failed
     login, an outcome line), as in Appendix A:
     ```
     {"scenario":"idle","scrollHeight":1737,"fits":false,"unmatched":[]}
     {"scenario":"running","scrollHeight":1746,"fits":false,"unmatched":[]}
     ```
   - In the worst-case screenshot, the header and Today card end at about 480 px. HelloWork adds about
     110 px and the run card about 1,070 px.
2. **Code.**
   - `pages/Dashboard.tsx`:
     - `ScannerStatusCard`/`ScannerStatusRow` (+ `averageDurationSeconds`, `formatEta`): 20-216.
     - Run-card helpers: `SourceRow`, `sourceColumns`, `sourceRejected`, `BySourceTable` (218-254),
       `CountryList` (256-267), `SectionLabel` (269-275).
     - `CurrentRun` and `CurrentRunCard`: 277-372.
     - `ConnectionBadge`: 374-384.
     - Funnel and log: `StageProgress` (386-406), `StageFunnelRow`/`StageFunnelLive` (408-471),
       `ActivityLog` (473-485).
     - Page component: `usePipelineEvents()` 490, `currentRun` 536-540, render 546-608.
   - `pages/Pipeline.tsx`:
     - `runErrorText`: 46-48.
     - `LiveRun`: 132-212. It polls `GET /pipeline/runs/{id}` every 2 s.
     - `Pipeline()`: 459-514. `activeRunId` 461, `listRuns` poll 464-473, auto-attach effect 475-482.
     - No SSE subscription today.
   - `grep -rn usePipelineEvents frontend/src`: used only by `Dashboard.tsx:490` (and test mocks).
   - `grep -rn "scannerControl\|scannerProgressLabel\|startHoldEnded\|triggerHelloWorkScan\|pauseHelloWorkScan\|resumeHelloWorkScan\|ScannerStatusCard"`
     finds non-test users only in `Dashboard.tsx` and `utils/index.ts`. Tests:
     `pages/__tests__/ScannerStatusCard.test.tsx`, `utils/__tests__/scannerControl.test.ts`.
   - `ScanResumed` (`api/core.ts:228-231`) is used only by `resumeHelloWorkScan` (`api/sources.ts:54-55`).
3. **SSE snapshot** (`src/api/routes/pipeline.py:135-161`). On connect, the server sends one
   `pipeline.snapshot`:
   - of the running run when there is one;
   - otherwise of the latest completed run.

   A page that subscribes while a search runs therefore gets that run at once.

### Root cause

- The Dashboard grew into the developer's run monitor: the run card, the scanner card and the connection
  badge.
- The richer live view was written on the Dashboard, while Recherches kept an older polling view.
- Nothing is wrong in the counts themselves. F1a fixed them.

### Classification & severity

- Classification: UI/UX. Feature-sized cleanup (one page slimmed, one view moved, one card removed).
- Severity: P2 (issue label).
- Size: Medium.
  - Frontend only. No API, schema or config change.
  - The `RunStats`/`PipelineEvent` contracts are unchanged. The moved component's props are unchanged.
- Regression risk: low to medium. The risk is in the live view on Recherches, which is new wiring there.

### Proposed solution

1. **Commit 1, pure move.**
   - Create `components/CurrentRunCard.tsx` with these items, moved verbatim from
     `Dashboard.tsx:218-485`:
     - `SourceRow`, `sourceColumns`, `sourceRejected`, `BySourceTable`, `CountryList`, `SectionLabel`;
     - `CurrentRun`, `CurrentRunCard`, `ConnectionBadge`;
     - `StageProgress`, `StageFunnelRow`, `StageFunnelLive`, `ActivityLog`.
   - Export `CurrentRunCard`, `ConnectionBadge` and `type CurrentRun`, and re-export them from
     `components/index.ts`, next to `TodayCard`.
   - Imports inside the new file come from sibling files (`./Card`, `./StatTile`, `./StatusBadge`,
     `./SourceStatus`, `./Chip`, `./ProgressBar`, `./DataTable`), not from `./index`, to avoid an import
     cycle.
   - `Dashboard.tsx` imports them. Its rendering is identical.
2. **Commit 2, remove the HelloWork card.**
   - Delete `ScannerStatusCard`, `ScannerStatusRow`, `averageDurationSeconds`, `formatEta`, the
     `ScannerStatus` interface and `<ScannerStatusRow />`.
   - Delete `utils/scannerControl.ts` and its two export lines in `utils/index.ts`.
   - Delete from `api/sources.ts`: `triggerHelloWorkScan`, `pauseHelloWorkScan`, `resumeHelloWorkScan`.
   - Delete from `api/core.ts`: `ScanResumed`.
   - Keep `getHelloWorkStatus`, `listHelloWorkScans`, `HelloWorkStatus`, `HelloWorkScanProgress` and
     `ScanState`, which the Recherches history and `HelloWorkStatus` still use.
   - Delete the translations `dashboard.scanner.*` and `scanner.*`.
   - Backend routes `POST /api/hellowork/{scan,pause,resume}` stay. This is a UI-only change, as decided
     for F3.
3. **Commit 3, slim the Dashboard and show the rich card on Recherches.**
   - **Dashboard:**
     - Keep the header: title, listed/total counts, run error, "Lancer la recherche". Remove
       `ConnectionBadge` from it.
     - Keep `GettingStarted`/`TodayCard`, and keep the "Parcourir les N offres pertinentes →" link.
     - Remove the run card and the "noRuns" `EmptyState`. The Today card already says "Aucune recherche
       pour le moment.", and `GettingStarted` covers an empty install.
     - Keep `usePipelineEvents()`. Use only `liveEvent` from it.
     - While a search runs (`isAlreadyRunning`), show one line right under the header:
       `<p role="status"><Link to="/pipeline">…</Link></p>`. Its text:
       - "⟳ Recherche en cours — {stage}", new key `dashboard.runningStage`, when
         `liveEvent?.status === 'running'`, `liveEvent.stage` is set, and the stage is one the card
         would show (`stageShown(liveEvent.stage, liveEvent.stats)`, see commit 3). `{stage}` is
         `stageLabel(liveEvent.stage)`, for example "Vérification des exigences".
       - Otherwise the existing `dashboard.pipelineRunning` ("⟳ Recherche en cours…"). This covers no
         live event yet, the #283 window where the run ended but the server still says `is_running`,
         and a hidden AI stage. The orchestrator always notifies `llm_eligibility`, even with AI off
         (`src/pipeline/orchestrator.py:1032`), so without this rule the line would briefly read
         "Vérification de l’éligibilité (IA)" in a run without AI (Red Team F6).
   - **Recherches:**
     - Replace `LiveRun` with `CurrentRunCard`, fed by one `usePipelineEvents()` in `Pipeline()`.
     - `ConnectionBadge` sits beside the "Recherches" title.
     - Run errors go through `runErrorText`.
     - The card hides the AI stages that did not run.
     - Remove `activeRunId` and the `getRun` poll.
   - Behaviour of the new Recherches card:
     - It is shown when a search runs, or when one ended while the page was open (title "Dernière
       exécution").
     - It is not shown when the page opens idle. The history right below already lists the latest
       run, as `LiveRun` did.

### Files/components affected

| File | Commit | Change |
|---|---|---|
| `frontend/src/components/CurrentRunCard.tsx` | 1 (new), 3 | moved card; 3: stage filter |
| `frontend/src/components/index.ts` | 1 | +2 export lines |
| `frontend/src/pages/Dashboard.tsx` | 1, 2, 3 | move out; delete scanner; slim render |
| `frontend/src/utils/scannerControl.ts` | 2 | deleted |
| `frontend/src/utils/index.ts` | 2 | 2 export lines removed |
| `frontend/src/api/sources.ts`, `frontend/src/api/core.ts` | 2 | 3 helpers + `ScanResumed` removed |
| `frontend/src/locales/fr/translation.json` | 2, 3 | keys removed / 1 added |
| `frontend/src/config/pipelineStages.ts` | 3 | `phase2Ran` helper (+5 lines) |
| `frontend/src/pages/Pipeline.tsx` | 3 | `LiveRun` → `CurrentRunCard`, SSE wiring, `runErrorText` signature |
| `README.md` (126-127, 174), `docs/reference.md` (253-254), `docs/windows-installer.md` (62) | 2, 3 | describe the new pages |
| Tests | 2, 3 | see Tests |

### Required changes

**Commit 1 — `refactor(frontend): move the run card out of the dashboard page`**

- Create `components/CurrentRunCard.tsx`:
  - Take `Dashboard.tsx:218-485` as is: the helpers listed in "Proposed solution", plus the section
    comments.
  - Add `export` to `CurrentRunCard`, `ConnectionBadge` and `interface CurrentRun`.
  - Imports (complete list, Red Team F7):
    - `useTranslation` from `react-i18next`;
    - `type TFunction` from `i18next` (used by `sourceColumns`);
    - `type RunStats`, `type SourceStats` from `../api/client`;
    - `PIPELINE_STAGES`, `type PipelineStageDef` from `../config/pipelineStages`;
    - `stageLabel`, `type ConnectionState`, `type ActivityEntry` from `../hooks/usePipelineEvents`;
    - `formatDuration`, `formatDateTime`, `runWallSeconds` from `../utils`;
    - the sibling components `Card`, `StatTile`, `StatusBadge`, `SourceStatus`, `Chip`, `ProgressBar`,
      and `DataTable` with `type DataTableColumn` (from `./DataTable`).
- `components/index.ts`: add `export { CurrentRunCard, ConnectionBadge } from './CurrentRunCard'` and
  `export type { CurrentRun } from './CurrentRunCard'`.
- `Dashboard.tsx`:
  - Delete lines 218-485.
  - Import `CurrentRunCard`, `ConnectionBadge` and `type CurrentRun` from `../components`.
  - Drop the now-unused imports: `SourceStats`, `StatTile`, `SourceStatus`, `Chip`, `DataTable`,
    `DataTableColumn`, `TFunction`, `PIPELINE_STAGES`, `PipelineStageDef`, `ConnectionState`,
    `ActivityEntry`. `stageLabel` is no longer used either; it comes back in commit 3.
    `useTranslation` stays: the Dashboard page and `ScannerStatusCard` use it.
  - Keep `ProgressBar`, `StatusBadge` and `formatDateTime`, which `ScannerStatusCard` still uses until
    commit 2.
  - Let `tsc` and `oxlint` decide the final import list.
- Proof: `npm test` passes with no test file touched. `RunCounts.test.tsx` and
  `Dashboard.runEnd.test.tsx` still render the card through the Dashboard.

**Commit 2 — `feat(frontend): remove the HelloWork card from the dashboard`**

- `Dashboard.tsx`:
  - Delete lines 20-216 and `<ScannerStatusRow />` (line 588).
  - Delete the imports `getHelloWorkStatus`, `triggerHelloWorkScan`, `listHelloWorkScans`,
    `pauseHelloWorkScan`, `resumeHelloWorkScan`, `ScanState`, `HelloWorkScanProgress`, `scannerControl`,
    `scannerProgressLabel`, `startHoldEnded`, `StartHold`, and any that become unused (`useState`,
    `ProgressBar`, `StatusBadge`).
- Delete `utils/scannerControl.ts`. Remove `utils/index.ts:10-11`.
- `api/sources.ts`:
  - Delete `triggerHelloWorkScan`, `pauseHelloWorkScan`, `resumeHelloWorkScan` (48-55).
  - The `ScanResumed` import becomes unused; remove it from the type import on line 2.
- `api/core.ts`:
  - Delete `ScanResumed` (228-231).
  - Its comment block 220-224 still describes `ScanState`. Reword its first line, "Used by the HelloWork
    scanner", so it no longer mentions pause/resume controls. One-line change.
- `translation.json`: delete `dashboard.scanner` (13 keys) and the top-level `scanner` block (7 keys).
  Check that nothing else uses them: the `grep` in Evidence §2, plus `npm run i18n:check`.
- Delete `pages/__tests__/ScannerStatusCard.test.tsx` and `utils/__tests__/scannerControl.test.ts`. The
  code they test is deleted; this is not weakening a test. The "no HelloWork card" assertion is in
  commit 3's new test.
  - Alternative: put that assertion in commit 2. The Dashboard test file is created in commit 3, so add
    it to `Dashboard.runEnd.test.tsx`'s "keeps the 5 s poll" case: `expect(calls).not.toContain('GET
    /hellowork/status')`. **Do this in commit 2.**
  - Place it at the end of that case, after the `advanceTimersByTimeAsync(5000)` step (Red Team F5).
    By then the scanner's query has certainly run. Right after the button appears, it may not have run
    yet, and the assertion could pass on the old code.
  - Proven to fail on c1dfa9a: a temporary copy of the test file with the assertion at that place,
    run with `npx vitest run`, gave:
    `AssertionError: expected [ 'GET /dashboard', …(4) ] to not include 'GET /hellowork/status'`,
    `Tests 1 failed | 2 passed (3)`. The copy was deleted afterwards.
- Docs:
  - `README.md:124-127`: replace "a scan also starts when you press **Scan now** on its dashboard card
    (and can be paused there)" with "you can also start it from **Paramètres › Exécutions quotidiennes ›
    Lancer maintenant**; its scans are listed on **Avancé › Recherches**".
  - `docs/windows-installer.md:62`: drop "(or **Scan now** on a scanner card)".

**Commit 3 — `feat(frontend): slim the dashboard and move the live run view to Recherches`**

- `config/pipelineStages.ts`: add, next to `eligibilityRan`:
  ```ts
  /** Whether the optional AI enrichment stage (phase 2) ran or runs in this run. */
  export function phase2Ran(s: RunStats): boolean {
    return Boolean(s.use_ai) || (s.phase2?.total ?? 0) > 0
  }
  ```
- `config/pipelineStages.ts` also gets the one rule both pages use:
  ```ts
  /** Whether a stage row is shown: the optional AI stages only when they ran or run. */
  export function stageShown(key: string, s: RunStats): boolean {
    if (key === 'llm_eligibility') return eligibilityRan(s)
    if (key === 'phase2') return phase2Ran(s)
    return true
  }
  ```
- `components/CurrentRunCard.tsx`, `StageFunnelLive` (Red Team F1):
  - Keep `currentIndex = PIPELINE_STAGES.findIndex(d => d.key === effectiveStage)` on the **full** list,
    exactly as today, and compute each row's status from its index in the full list.
  - Filter only at render: `PIPELINE_STAGES.map((def, i) => …)` skips (`return null`) a row when
    `!stageShown(def.key, stats)`.
  - Why: the orchestrator always notifies `llm_eligibility`, even with AI off
    (`src/pipeline/orchestrator.py:1032`). If the list were filtered before `findIndex`, a hidden
    current stage would give index −1 and turn every row "pending". With the full-list index, the rows
    before it stay "done" and the rows after it "pending".
  - `eligibilityRan` falls back to `use_ai` while `llm_eligibility.ran` is not yet recorded, so during
    a run with AI off both AI rows are hidden from the start.
  - `StageProgress` (the bar under the stage title) and the stage title `stageLabel(run.stage)` are not
    filtered. While the hidden stage is current, the card title reads "Vérification de l’éligibilité
    (IA)" for the moment the pass-through takes. This is accepted on Recherches, the detailed view; the
    Dashboard line uses `stageShown` and falls back to the stage-less text.
  - The rest of the card is unchanged. That includes the model chip: the owner removed it from the
    Dashboard, not from the detailed view.
- `pages/Pipeline.tsx`:
  - Delete `LiveRun` (132-212).
  - Change `runErrorText(run: PipelineRun, t)` to accept `Pick<PipelineRun, 'status' | 'error'>`, and
    `isInterruptedRun` the same way. Behaviour is unchanged.
  - In `Pipeline()`:
    - Remove `activeRunId` and the auto-attach effect.
    - Add `const { connection, liveEvent, activity } = usePipelineEvents()`.
    - `listRuns` `refetchInterval`: 2000 while `d?.some(r => r.status === 'running') ||
      liveEvent?.status === 'running'`, else `false`.
    - Add an effect: when `liveEvent?.status` becomes `completed` or `failed`, run
      `queryClient.invalidateQueries({ queryKey: ['runs'] })`. Same pattern as `Dashboard.tsx:503-507`.
      This makes the finished run appear in the history.
    - Build the card's input:
      ```ts
      const runningRow = runs?.find(r => r.status === 'running')
      // A snapshot of the latest completed run (sent on connect when idle) is history, not a live run.
      const watched = liveEvent && (liveEvent.status === 'running' || liveEvent.type !== 'pipeline.snapshot') ? liveEvent : null
      const row = runs?.find(r => r.id === (watched?.run_id ?? runningRow?.id))
      const currentRun: CurrentRun | null = watched
        ? { status: watched.status, stage: watched.stage, stats: watched.stats,
            error: runErrorText({ status: watched.status, error: watched.error }, t),
            startedAt: row?.started_at ?? null, completedAt: row?.completed_at }
        : runningRow
          ? { status: 'running', stage: runningRow.stats.current_stage || '', stats: runningRow.stats,
              error: null, startedAt: runningRow.started_at, completedAt: null }
          : null
      ```
      With SSE offline, the polled running row still feeds the card, without an activity log.
    - Render, after the `<h1>` row: `{currentRun && <CurrentRunCard run={currentRun} activity={activity}
      isLive={currentRun.status === 'running'} />}`.
    - Put `<ConnectionBadge connection={connection} />` in the title row. Make the `<h1>` a flex row
      like the Dashboard header.
    - The `isLive` rule means a run that ended while watched shows "Dernière exécution" with its date
      and duration, once the `runs` refetch gives `started_at`. Before that, `startedAt` is null and no
      subtitle is shown, which is the card's existing behaviour.
  - Imports:
    - Drop `getRun` and `LoadingState` only if unused; `LoadingState` stays, the history uses it.
    - Add `useQueryClient`, `usePipelineEvents`, `CurrentRunCard`, `ConnectionBadge`, `type CurrentRun`.
- `pages/Dashboard.tsx`:
  - `const { liveEvent } = usePipelineEvents()`. Drop `connection` and `activity`.
  - Delete the `currentRun` construction (536-540), `ConnectionBadge` (551), the `!liveEvent &&
    d.is_running` span (556-560), and the card/EmptyState block (590-598).
  - `isAlreadyRunning = liveEvent?.status === 'running' || d.is_running`. This is equivalent to today:
    `currentRun.status` was `liveEvent.status`, or `latest_run.status`, which is always `completed`
    because `get_latest_completed_run` returns completed runs only.
  - Today's `GettingStarted` condition `!currentRun && d.total_jobs_in_db === 0` becomes
    `!liveEvent && !d.latest_run && d.total_jobs_in_db === 0`. Same truth table.
  - The running line goes under the header (see Proposed solution). Import `stageLabel` from
    `../hooks/usePipelineEvents` and `stageShown` from `../config/pipelineStages`. Stage text only when
    `liveEvent?.status === 'running' && liveEvent.stage && stageShown(liveEvent.stage, liveEvent.stats)`.
  - Update the stale comment at `Dashboard.tsx:509-511` (Red Team F6). It says there is no need to go to
    the Pipeline page to watch a run. New text: "Starts a search from the Dashboard; the live view is on
    Recherches (/pipeline), linked from the running line".
  - Remove the unused imports: `CurrentRunCard`, `ConnectionBadge`, `CurrentRun`, `EmptyState`,
    `formatDuration`, `runWallSeconds`, `RunStats`, … as `tsc`/`oxlint` report.
- `translation.json`:
  - Delete `dashboard.noRuns` and `pipeline.live.*` (11 keys: connecting, running, complete, failed,
    stage, phase2Stage, aiProgress, aiFailed, aiPercent, aiElapsed, aiEnabled).
  - Add `dashboard.runningStage: "⟳ Recherche en cours — {stage}"`.
  - `dashboard.liveRun`, `latestRun`, `tiles.*`, `sections.*`, `moreErrors`, `connection.*`, `funnel.*`
    and `sourceTable.*` stay. `components/CurrentRunCard.tsx` uses them.
  - Their `dashboard.` prefix is now historical. Renaming them is a follow-up, not done here, to keep the
    diff small.
- Docs:
  - `README.md:174`: "Trigger a pipeline run from the dashboard and watch its progress live" → "Start a
    search from the dashboard; watch it live on **Avancé › Recherches**".
  - `docs/reference.md:253-254`:
    - `/`: "Today card (last search, top matches, source health, next run), search button, one-line
      progress while a search runs".
    - `/pipeline`: "Live run view via Server-Sent Events (stages, sources, countries, activity), run
      history with funnel chart, HelloWork scan history".

### Tests to add or modify

All tests are in `frontend/src/`. "Fails before" means against the code before the commit that adds the
test.

| Commit | Test | Asserts | Fails before? |
|---|---|---|---|
| 1 | none | `npm test` passes, no test file changed (proof of the pure move) | n/a |
| 2 | `pages/__tests__/Dashboard.runEnd.test.tsx` › "keeps the 5 s poll when no run just ended": add `expect(calls).not.toContain('GET /hellowork/status')` | the Dashboard no longer polls the scanner | yes (the card polls it) |
| 2 | delete `pages/__tests__/ScannerStatusCard.test.tsx`, `utils/__tests__/scannerControl.test.ts` | tested code deleted | n/a |
| 3 | **new** `pages/__tests__/Dashboard.slim.test.tsx` — "shows only the Today card and the button" | Dashboard with `latest_run` = fixture `pipelineRun` with `errors: ['HTTP 429 on page 3']`, `liveEvent` = snapshot of it: no `ÉTAPES DE LA RECHERCHE`, no `role=table`/`row`, no `paraphrase-multilingual-MiniLM-L12-v2`, no `HTTP 429 on page 3`, no `PAR PAYS`, no `● En direct`; `getByText('Aujourd’hui')` (the `Card` title is a `div`, not a heading — Red Team F4) and button `Lancer la recherche` present | yes (the run card shows all of them) |
| 3 | same file — "a running search is one line linking to Recherches" | `liveEvent` running, stage `requirements_gate`, `is_running: true`: `getByRole('link', { name: '⟳ Recherche en cours — Vérification des exigences' })` has `href="/pipeline"`; no stage rows | yes (no such link) |
| 3 | same file — "without a live event the line has no stage" | `liveEvent` null, `is_running: true`: link `⟳ Recherche en cours…` to `/pipeline` | yes (today it is a plain span, not a link) |
| 3 | `pages/__tests__/RunCounts.test.tsx`: the two "Dashboard: …" cases become "Recherches live view: …" | same assertions, unchanged numbers (`['0','810','0']`, `['11561','9000','6121']`, no `-810`, `15,931 / 15,931`, not `/ 11,561`), on `<Pipeline />` with the module mock returning `{ type: 'pipeline.progress', run_id: run.id, status: 'running', stage: 'personalize', stats: run.stats, … }`. The stage must be `'personalize'` (Red Team F3), not `run.stats.current_stage`: that fixture value is `'completed'`, which is no stage key, so every row would be "pending" and show `–` instead of `15,931 / 15,931`. With `personalize` current, validation is "done" and shows its counts. The mock becomes `let liveEvent` set per test; the third case keeps `null`. `rowOf` finds the live card's rows (the history row is collapsed) | the moved cases fail before commit 3 (Recherches shows no per-source table outside history) |
| 3 | **new** `pages/__tests__/PipelineLiveRun.test.tsx`, real `usePipelineEvents` with a recording `FakeEventSource` (`static instances`, `emit(type, data)` calls the stored listeners) — "one subscription" | rendering `<Pipeline />` creates exactly 1 `EventSource` (`/api/pipeline/events`), and no `GET /pipeline/runs/<id>` is requested | yes (0 today; `LiveRun` polls `/pipeline/runs/<id>`) |
| 3 | same file — "AI stages hidden when AI is off" | emit `pipeline.progress` running, `use_ai: false`, stage `score`: rows `Notation`, `Contrôle des exigences` present; `Contrôle d’éligibilité (IA)` and `Compréhension IA` absent | yes (no stage rows on Recherches today) |
| 3 | same file — "AI stages shown when AI is on" | same with `use_ai: true`, `llm_eligibility: { ran: true }`, `phase2: { total: 10, completed: 3 }`: both AI rows present | yes (no stage rows) |
| 3 | same file — "a run interrupted while watched reads in French" (a guard, see the note below) | emit `pipeline.failed`, `error: 'Run interrupted: owning process …'`: `const err = screen.getByText(/^Recherche interrompue/)` is present and `err.textContent` does not contain `Run interrupted`. The assertion is scoped to the card's error line, not to the whole page (Red Team F2, option a) | yes (`LiveRun` is never shown for a run first seen by SSE; the card does not exist) |
| 3 | same file — "a hidden current stage keeps the earlier rows done" (Red Team F1) | emit `pipeline.progress` running, `use_ai: false`, stage `llm_eligibility`, `requirements_gate_input: 700`, `requirements_gate_passed: 640`: row `Contrôle des exigences` shows `640 / 700` (done), row `Notation` shows `–` (pending), no `Contrôle d’éligibilité (IA)` row | yes before commit 3 (no stage rows on Recherches); would also fail with the filter-before-`findIndex` version, where every row shows `–` |
| 3 | `Dashboard.slim.test.tsx` — "a hidden AI stage is not named on the Dashboard" (Red Team F6) | `liveEvent` running, stage `llm_eligibility`, `use_ai: false`: link text is `⟳ Recherche en cours…`, not `… — Vérification de l’éligibilité (IA)` | yes (no such link today) |
| 3 | same file — "the activity log and connection badge" | after `onopen` + two events: `ACTIVITÉ` section lists them; `● En direct` visible | yes |
| 3 | same file — "idle page shows no live card" | emit only `pipeline.snapshot` with `status: 'completed'`: no `Exécution en direct`/`Dernière exécution` title; history present | no (guards the snapshot rule; passes before too, since `LiveRun` is absent when idle) |
| 3 | `pages/__tests__/PipelineHistory.test.tsx` › "does not show the id of the run in progress either": replace `waitFor(… toContain('En cours…'))` with `await screen.findByText('Exécution en direct')` | the running run is now shown by the rich card (title "Exécution en direct"); `pipeline.live.running` "⟳ En cours…" is deleted. The test's assertion, no `RUNNING_ID` in the page, is unchanged | n/a (adapted, not weakened) |

Unchanged and expected to pass:
- `Dashboard.runEnd.test.tsx`: the Dashboard still destructures `liveEvent` from the mocked hook, and the
  #283 refetch logic is untouched.
- `TodayCard.test.tsx`.
- `test/axe.test.tsx` and `test/routes.test.tsx`: their `FakeEventSource` is enough for one subscription.
- `i18n/__tests__/pseudoLocale.test.tsx`: its `/hellowork/*` mocks are still used by the Recherches
  history.

**Note on the interrupted-run test (Red Team F2).**
- The activity log also receives the failed event. `eventActivityText`
  (`hooks/usePipelineEvents.ts:50-51`) writes "Échec : {error}" with the raw English error. A page-wide
  "no `Run interrupted`" assertion would therefore fail. The test is scoped to the card's error line.
- **Option (a) is chosen: scope the assertion; do not map the error in `eventActivityText`.** Why:
  - The path is a guard. An interrupted run is closed by startup recovery (`recover_stale_runs`,
    `src/storage/runs.py`), which publishes no SSE event.
  - The SSE snapshot (`src/api/routes/pipeline.py:146-147`; recovery runs at startup, `src/api/app.py:147`) carries only the current run or the latest
    *completed* run, never a recovered failed one.
  - The polled fallback uses only `running` rows.
  - So the raw English text cannot reach the activity log in practice. Option (b) would move
    `isInterruptedRun` into a shared module and touch the shared hook for a path that does not happen.
- The card still maps the error through `runErrorText`, so a future event path is covered there.
- The French mapping of failure text in the activity log joins follow-up 3 (collector errors in French).

**1280×800 check (commit 3, not committed):**
- Run Appendix A against the built app for `idle` and `running`, with the worst-case Today card.
- Report both `scrollHeight` values. Both must be ≤ 800.
- Expected about 560-620 px, from the c1dfa9a screenshot: the Today card ends at about 480 px, plus a
  running line of about 30 px and the browse link of about 50 px.
- Also take a `/pipeline` screenshot in the `running` scenario to check by eye that the card renders
  without the AI rows. That screenshot has no height limit.

### Migration / compatibility

- No API, schema, config or stored-data change. `RunStats`/`PipelineEvent` are read as before.
- Backend `POST /api/hellowork/{scan,pause,resume}` stay. Scripts or curl users are unaffected.
- `scanner.*` and `dashboard.scanner.*` translations are deleted. The app is French-only (#341), so there
  is no other catalogue.

### Regression risks

- **A HelloWork scan paused from the card before upgrading stays paused.**
  - `src/scheduler/service.py:151-152`: a scan the user paused stays paused "until resumed on its card".
  - Once the card is gone, only `POST /api/hellowork/resume` resumes it.
  - New pauses cannot happen: the Pause button is gone too.
  - The owner accepted "runs only on its daily schedule until #344". This edge is reported to the
    orchestrator; proposed follow-up below.
- **Interrupted and rate-limited scans keep resuming** through the scheduler as today. Settings ›
  "Exécutions quotidiennes" › "Lancer maintenant" still starts a HelloWork run until #344 changes that
  card.
- **Recherches now holds an SSE connection while open.** This is the same endpoint and cost as the
  Dashboard, and only one page is mounted at a time.
- **Snapshot rule.** A completed snapshot on connect must not show a stale "live" card. This is covered
  by the "idle page shows no live card" test.
- **Two per-source tables on Recherches.**
  - The live card's table has Collectées / Acceptées / Rejetées.
  - The history detail's table has Collectées / Reprises / Acceptées.
  - Both predate F1b. Unifying them is a follow-up.
- **Lost from Recherches' old `LiveRun`:**
  - the "✓ IA (phase 2) activée" line: the AI rows and the model chip show it now;
  - the phase-2 text "N/M analysées": `StageProgress` shows a phase-2 bar with N / M and %;
  - the "Parcourir les résultats →" link after completion: the history row's detail panel and the
    Dashboard link keep it.
- **Collector errors (`stats.errors`) stay raw English** in the moved card, as in the history panel today.
  The orchestrator asked only for the run error. Translating collector errors is a follow-up.

### Acceptance criteria

- At 1280×800 the Dashboard `scrollHeight` is ≤ 800 px in the worst-case `idle` and `running` scenarios
  of Appendix A. Report the numbers.
- Content of the Dashboard:
  - It has: header counts, "Lancer la recherche", the Today card (unchanged), the browse link, and
    during a search one line "⟳ Recherche en cours — <étape>" linking to `/pipeline`.
  - It has none of: tiles, stage rows, source/country tables, activity log, run/collector errors, model
    chip, connection badge, HelloWork card.
- Recherches shows the rich live card while a search runs. It does not show AI rows for stages that did
  not run, shows the interrupted-run error in French, and opens exactly one `EventSource`.
- Every count shown equals the run's `RunStats`, and none is negative (F1a tests moved and green).
- `npm run lint`, `npx tsc -b`, `npm test`, `npm run i18n:check`, `npx vite build` are green at each
  commit. `ruff`/`mypy` are not applicable (no Python change).

### Out of scope / follow-ups (propose as issues; not done here)

1. Rename the `dashboard.{liveRun,latestRun,tiles,sections,connection,funnel,sourceTable,moreErrors}`
   keys to `pipeline.*`, now that only Recherches uses them.
2. One per-source table on Recherches: merge the live card's and the history panel's columns.
3. Translate collector errors (`stats.errors`) on Recherches into French.
4. A user-paused HelloWork scan has no UI to resume it after F1b. Fold this into #344, which already
   rewrites how HelloWork scans start, or resume paused scans in the B4 chain.
5. #344 plan line 740 relies on the Resume button through `scannerControl`. Update that plan.
6. A "Prochaine recherche" line still shows until #344 removes it, as the owner decided.

### Size estimate

| Commit | Non-test lines | Of which pure move / deletion |
|---|---|---|
| 1 | about 285 (270 moved out + 270 moved in, counted once, + about 15 import lines) | about 270 moved |
| 2 | about 330 deleted, about 5 edited | deletion only (card 197, `scannerControl.ts` 83, API 13, i18n about 25, docs 2) |
| 3 | about 140 deleted, about 90 added or edited | `LiveRun` 81 and i18n 13 deleted |

- **Excluding the pure move, the slice changes about 560 non-test lines, about 470 of them deletions.**
  It adds or edits about 95 lines.
- The total is above the 300-line flag only because of deletions.
- Behaviour-bearing new code is about 60 lines: Pipeline wiring, the Dashboard line, the stage filter.
- Files: about 12 non-test files over three commits, at most 9 in one commit.

---

## Appendix A — 1280×800 check script (scratchpad; not committed)

Prerequisites: build with `--outDir` in a scratch directory and serve it with `vite preview` (see
Evidence §1). The script needs Node 22 with `--experimental-strip-types`, so it can import
`src/test/apiFixtures.ts`, and the preinstalled `playwright`.

```js
// usage: OUT=<dir> node --experimental-strip-types measure.mjs <frontendDir> <baseUrl> idle|running
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
const [frontend, base, scenario = 'idle'] = process.argv.slice(2)
const { chromium } = createRequire('/opt/node-tools/')('playwright')
const fx = await import(pathToFileURL(`${frontend}/src/test/apiFixtures.ts`).href)
const unmatched = new Set()
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } })
await page.route('**/api/**', route => {
  const p = new URL(route.request().url()).pathname
  if (p === '/api/pipeline/events') {
    if (scenario === 'running') {
      const ev = { type: 'pipeline.snapshot', run_id: 'run-2', status: 'running', stage: 'requirements_gate',
        stats: { ...fx.runStats, current_stage: 'requirements_gate' }, timestamp: '2026-10-20T09:30:00Z', error: null }
      return route.fulfill({ status: 200, contentType: 'text/event-stream', body: `event: pipeline.snapshot\ndata: ${JSON.stringify(ev)}\n\n` })
    }
    return route.fulfill({ status: 204, body: '' })
  }
  if (p === '/api/settings/onboarding') return route.fulfill({ json: { completed: true } })
  if (p === '/api/jobs') return route.fulfill({ json: [0, 1, 2, 3, 4].map(i => ({ ...fx.job, id: `job-${i}`, title: `Offre numéro ${i} avec un titre assez long pour la ligne` })) })
  if (p === '/api/scheduler/status') return route.fulfill({ json: { schedules: [{ id: 'pipeline_daily', next_run_at: '2026-10-21T08:00:00+00:00' }] } })
  if (p === '/api/jobs/count') return route.fulfill({ json: { count: 412 } })
  let body = fx.resolveFixture(p)
  if (p === '/api/dashboard') {
    // worst case for the Today card: two failed sources, a suspect one, a failed login, an outcome line
    const stats = { ...fx.runStats, outcome: 'no_new_offers',
      by_source: { ...fx.runStats.by_source, bundesagentur: { ...fx.runStats.by_source.bundesagentur, status: 'failed' } },
      incomplete_sources: { indeed: 'suspect_empty', 'france-travail': 'ft_auth_failed' },
      errors: ['HTTP 429 on page 3', 'Timeout after 30s'] }
    body = { ...body, listed_total: 412, latest_run: { ...fx.pipelineRun, stats } }
    if (scenario === 'running') body = { ...body, is_running: true, current_run_id: 'run-2' }
  }
  if (body === undefined) { unmatched.add(`${route.request().method()} ${p}`); return route.fulfill({ status: 404, json: {} }) }
  return route.fulfill({ json: body })
})
await page.goto(`${base}/`)
await page.getByRole('heading', { name: 'Tableau de bord' }).waitFor()
await page.waitForTimeout(1500)
const h = await page.evaluate(() => document.documentElement.scrollHeight)
await page.screenshot({ path: `${process.env.OUT ?? '.'}/dashboard-${scenario}.png`, fullPage: true })
console.log(JSON.stringify({ scenario, scrollHeight: h, fits: h <= 800, unmatched: [...unmatched] }))
await browser.close()
```

For the Recherches screenshot, run the same script with `page.goto(`${base}/pipeline`)` and the heading
`Recherches`.

## Red Team verdict — round 1 (plan)

VERDICT: APPROVE (size medium; F1–F3 to be added before implementation)
PLAN_SHA256: 1b7064d10222f0af8596a7ce53cb4ac8452455b07cb1f692cef633ae3ff5be9a

- F1 · medium · stage filter before `findIndex` turns every row pending when the current stage (`llm_eligibility`, always notified) is hidden; compute index on full `PIPELINE_STAGES`, filter at render; add "hidden current stage" test.
- F2 · medium · interrupted-run test fails: activity log (`eventActivityText`) shows the raw English error; scope the assertion or map it in `eventActivityText`; note the path is a guard (startup recovery publishes no event).
- F3 · medium · `RunCounts` migration must use a `pipeline.progress` event with `stage: 'personalize'`, not `run.stats.current_stage` (`'completed'`).
- F4 · low · "Aujourd’hui" is not a heading (`Card` title is a div); use `getByText`.
- F5 · low · put the no-`/hellowork/status` assertion after the timer advance; prove it fails on c1dfa9a.
- F6 · low · Dashboard line shows the AI eligibility stage when AI is off; use the stage-less text then; update stale comment at `Dashboard.tsx:509-511`.
- F7 · low · list `useTranslation`, `type TFunction`, `type DataTableColumn` in commit 1 imports.

## Dispositions — round 1

F1: accepted — fixed in F1b › Required changes › Commit 3 (`stageShown`; `StageFunnelLive` keeps the full-list `findIndex` and filters at render) and Tests ("a hidden current stage keeps the earlier rows done").
F2: accepted — option (a); fixed in F1b › Tests (interrupted-run test scoped to the card's error line) and "Note on the interrupted-run test" (why (a): no event path carries an interrupted run; startup recovery publishes none, the snapshot is current-or-latest-completed only).
F3: accepted — fixed in F1b › Tests (`RunCounts.test.tsx` row: `pipeline.progress` event with `stage: 'personalize'`, and why `'completed'` fails).
F4: accepted — fixed in F1b › Tests (`Dashboard.slim.test.tsx` uses `getByText('Aujourd’hui')`).
F5: accepted — fixed in F1b › Required changes › Commit 2 (assertion after the 5 s timer advance; shown to fail on c1dfa9a with `expected [ 'GET /dashboard', …(4) ] to not include 'GET /hellowork/status'`).
F6: accepted — fixed in F1b › Proposed solution (running-line rule), Required changes › Commit 3 (`stageShown` on the Dashboard line; stale comment at `Dashboard.tsx:509-511` updated) and Tests ("a hidden AI stage is not named on the Dashboard").
F7: accepted — fixed in F1b › Required changes › Commit 1 (complete import list incl. `useTranslation`, `type TFunction`, `type DataTableColumn`; `useTranslation` kept in `Dashboard.tsx`).

## Red Team verdict — round 2 (plan)

VERDICT: APPROVE — F1–F7 resolved.
PLAN_SHA256: 6d596abc9e402655d08a43d446268ffcbe05a9e22aa01efb6c3618e48c48f2e9 (approved hash; text below this line is bookkeeping)

- F8 · low · "Note on the interrupted-run test" quotes the activity text as "Échec : {error}"; the real text is "Échec de la recherche — {error}" (`pipelineEvents.failedWithError`). Wording only, no design change — noted here instead of editing the approved body.

Status: Approved for implementation (2026-12-07). Done 3137d5f (45c863c, b3535ed, 3137d5f), 2026-12-07.
