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
