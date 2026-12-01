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
