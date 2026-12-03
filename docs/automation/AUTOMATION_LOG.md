# Automation log

Append-only record of significant actions, decisions, failures and completed work by the
`/issue-run` workflow. Newest session at the bottom. One line per action; link issues and PRs.

## 2026-12-01 — system set-up (issue #333)

- Audit: repo `ItackFPS/Find-Your-Job-With-AI-Public` (public), `origin/main` 5c219b2. Ruleset
  `Protect main` (PR required, checks `test`/`frontend`/`gitleaks`), auto-merge off. Owner's main
  checkout has private-repo `main` history → never used; all work in
  `FYJ-workspace/public-repo-worktrees/`.
- Owner chose state in repo (`docs/automation/`); approved the design with conditions C1–C5.
- Created issue [#333](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/333),
  branch `feat/333-issue-automation`.
- Registry generated from GitHub: 51 open issues, 51 rows. Existing PRs #327–#332 set to
  "Red Team review (existing PR, C2)". #262/#263/#264 marked owner-only.
- Imported 6 confirmed owner decisions with sources; 1 open question (who merges #330).
- CI blocker found on #334: required `frontend` check failed at `npm audit` — react-router
  advisories GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj (high), GHSA-mjj8-rxh9-q8f5 (medium),
  published 2026-12-01; every PR affected. Creating a tracking issue was refused by the
  permission check → recorded as a proposed issue awaiting the owner; fixed on a no-issue branch
  (CLAUDE.md §11.2 trivial path).
- [PR #335](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/335): react-router(-dom)
  7.18.2 → 7.18.7. Red Team plan review round 1 APPROVE (one factual correction applied:
  dev → devOptional flips); final review APPROVE at 627005a (verdict posted as PR comment). C4 check
  passed (base repo/main, head == reviewed SHA). **Merged** 2026-12-01 as `28e9596`
  (`--squash --match-head-commit`). `main` merged into #334.
- #275 (validation issue): plan by implementer (race in the test: fake pipeline sleeps 0.05 s,
  `complete_run` overwrites `use_ai`; 16/50 failures on main). Red Team plan review round 1
  APPROVE with independent harness (12/30 baseline failures, gated fix 50/50, mutation still
  fails). Process deviation: reviewer opened the plan before its own investigation (disclosed) →
  agent file tightened (commit cdea7be on #334).
- Lifecycle validation note: no Red Team rejection occurred on the first three reviews; both
  plans were approved honestly with evidence (no rejection quota, owner condition C1).
- [PR #336](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/336) (#275): implemented
  test-first (Event gate instead of 0.05 s sleep; 30 s timeout adopted from the Red Team nit).
  Evidence: 50/50 in-process, 10/10 fresh processes, slowed read 20/20, mutation still fails,
  full suite locally 5771 passed / 2 known CRLF-only failures in 31 min 19 s. Final Red Team
  APPROVE at 03bfead (own harness: 50/50, 0.5 s slowed read 10/10, mutation 3/3 fail). C4 passed.
  **Merged** `140546d`; #275 closed by the PR. Lifecycle validated end to end.
- [PR #327](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/327) (#320, existing PR,
  C2): issue re-checked valid on main; `main` merged in (2088484). Combined Red Team review round 1
  **REQUEST_CHANGES**: the reactivation toast promised collection for Indeed/HelloWork, which
  also need their choice switch (`src/app_settings.py:107`) — verified by the orchestrator.
  Implementer revised test-first (e2d05d6: conditional wording naming the switch; neutral text
  when the source is not set up). Round 2 review in progress.
- Skill: existing PRs get one combined Red Team review (PR body + acceptance criteria as the plan);
  full local suite (~30 min here vs ~6 min CI) only for shared `src/` or non-low-risk changes.
- #327 round 2 APPROVE → C4 passed → **Merged** `1118225`; #320 closed.
- [PR #328](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/328) (#321, existing PR):
  combined review APPROVE → C4 passed → **Merged** `2b3c59c`; #321 closed. Reviewer grepped the
  PR head before writing its own investigation (disclosed) → agent file: search `origin/main`.
- [PR #329](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/329) (#322): round 1
  REQUEST_CHANGES (unused budget, unreached slugs) and round 2 REQUEST_CHANGES (budget is per
  attempt, not per scan run) → implementer revised the plan twice; round 3 plan review running.
- [PR #332](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/332) (#260): round 1
  REQUEST_CHANGES (recorder-level gate test, batched purge, docs) → 3044b5e, 99930b9, 219e2cf.
  Round 2 **APPROVE** at 219e2cf (mutations M1/M2 caught; 184 MB WAL probe 11 MB peak), posted as
  PR comment. **Merge held**: #260 Q2 (fresh-install backup copy) awaits the owner.
- #330 and #331: `origin/main` merged in (fe4bf6b, 321271c). #330 is not auto-merged (#323 Q4).
- Skill fix: `gh pr view` has no `baseRepository` field; C4 now checks `url` + `isCrossRepository`.
- Registry fix: closed rows had been inserted at the top of the open table; moved to "Recently
  closed". 48 open issues == 48 rows.

## 2026-12-02 — workflow change and batch 2026-12-02

Owner decisions (chat, 2026-12-02), applied to CLAUDE.md and the `/issue-run` skill: work directly
on `main` (no branches, no PRs; "Protect main" ruleset deleted by the owner); owner questions are
asked in chat, not written to `ISSUE_DECISIONS.md`; all questions first, then one plan; the Red Team
reads as a newcomer, asks until nothing is open, and runs a claudex-loop style loop (same reviewer
resumed, findings with ids/severity, dispositions per finding, approval bound to the plan hash or
head SHA, max 5 rounds; Claude reviewer only); from now on one bug issue at a time.

- Open PRs #329, #330, #331, #332 squash-merged on the owner's instruction ("close the active pr if
  they are done"); #334 merged on "squash every branch into main". #332 was merged while #260 Q2 was
  still open; the owner then answered Q2 ("Only when needed"; follow-up: upgrades with a journal
  younger than 90 days get "No copy"). Follow-up pushed as 65a0aed (plan R1 APPROVE; implementation
  R1 APPROVE, low findings: test assertion wording, docs/docstring wording).
- Batch #324, #274, #268, #266, #325, #283 — owner answers quoted in
  `plans/integration-2026-12-02.md` (A.5/A.6). Plan review: R1 REQUEST_CHANGES (3 high: Spring
  framework path re-adding java; lab/evaluation bundles without presets; end event published before
  the runner frees its slot — plus 1 medium, 11 low), all 15 accepted; R2 APPROVE (F16, F17 low).
  Implementation reviews, all round 1 APPROVE:
  - #324 `8ca39e1` (plan commit `efedd08`) — no findings.
  - #274 `38d97d3` — no findings; two deviations accepted.
  - #268 `c3ccac6` — low F18 (decision delete not re-checking the jobs row), F19 (repeated backup
    copies if the delete keeps failing), F20 (three extra probe tests).
  - #266 `6fd9eb7`, `79419a2`, `b260b9b` — low F21 (orchestrator wiring only covered by E2E tests,
    which need the semantic model), F22 (R-pattern docstring wording), F23 (titles whose job word is
    outside the list, e.g. "Team Leader Java", no longer checked — documented in ADR 0029), F24
    (comment on PROMPT_VERSION vs build_prompt_v2). #266 stays open until the owner creates the
    follow-up issue for moving the IT word list (AC2).
  - #325 `ce5eb5d` — no findings; byte-identical old/new parity probe over 14 filter sets;
    dashboard 6.7 s → 0.29 s on 7,000 offers.
  - #283 `02484c2`, `fd404a5` — low F25 (run_id guard of the fast poll untested); end event → slot
    released 0.019 s, worst case ≈ 0.9 s.
- Local full suite at every push: the same 46 pre-existing failures (semantic-model download
  blocked by this container's proxy, plus environment-specific tests); CI green on main.
- Proposed follow-up issues (owner to decide): move the IT word list to `config/presets/it.yaml`
  (#266 AC2); IT skill tags on non-IT offers (normalize fallback); #268 F18–F20; #266 F22/F24 and
  #260 wording; optionally more role words ("leader", "chef de projet").

## 2026-12-03 — /issue-run for #258

- Triage: every acceptance criterion already met on `main` — `VALIDATED_COLLECTORS` =
  france_travail, france_travail_web, indeed, hellowork with validation records in
  `docs/collector-validation.md` (#326 `5c219b2`, #330 `0ba80b7`); Settings reactivation via
  `POST /api/collection/reactivate` with tests (#327 `1118225`). No worktree, plan or review needed.
- Owner, 2026-12-03, "Should I close #258?": "Close it (Recommended)". Closed with a comment
  listing the delivering commits.
- Follow-up issues question: owner answered "i don't know fix everything …" — clarification given
  in chat; pending.

## 2026-12-03 — Follow-ups, item 1: move the IT word list to `config/presets/it.yaml` (#266 AC2)

- Owner, 2026-12-03: "then yes do the change" for the four follow-ups (1 word list, 2 IT skill tags on
  non-IT offers, 3 #268 F18–F20, 4 wording + F25 test), one at a time. No GitHub issues created.
- Owner, 2026-12-03: "don't go though red team for small task like moving word list". The
  investigation showed ~250–400 lines over ~10 files; asked again:
  - Review: "Full review".
  - Scope: "Main list only (Recommended)" — the smaller IT-leaning lists (`_GENERIC_NON_TECH_TOKENS`,
    `_DOMAIN_FAMILY_SYNONYMS`, `_TECHNICAL_CONTEXT_CUES`) stay in code for a later task.
  - Older preset copies without the list: "Use the app's list (Recommended)" (fallback to the shipped
    presets, with a warning).
  - #266: "Yes, close #266 (Recommended)".
- Orchestrator technical choices (behaviour-preserving, not owner questions): AI "known" check keeps
  families/aliases for every profile as today; R/.NET rules moved exactly (no widening); presets hash
  in the strategy manifest left for a follow-up.
