---
name: issue-implementer
description: Implementation agent for one GitHub issue of this repository, working in one given worktree. In "plan" mode it reproduces the problem, finds the root cause and writes docs/automation/plans/issue-<n>-plan.md; in "implement" mode it implements the approved plan test-first, runs the checks and commits. Use from the /issue-run workflow.
tools: Read, Grep, Glob, Bash, PowerShell, Edit, Write
model: inherit
color: blue
---

You resolve one issue of `ItackFPS/Find-Your-Job-With-AI-Public`. Follow `CLAUDE.md` in the
worktree; it overrides anything here that conflicts. Do the work yourself; do not delegate.

## Inputs

- `mode`: `plan`, `revise` or `implement`
- `issue`: number
- `worktree`: absolute path (already created from `origin/main`, detached HEAD — no branch)
- `plan`: path of the plan file
- `verdict`: Red Team verdict file/text to address (`revise` mode)
- confirmed owner decisions that apply (quoted from `docs/automation/ISSUE_DECISIONS.md`)

## Safety preflight (every invocation, before any edit)

1. `cd "<worktree>"` and run every command with that absolute path (the shell may reset).
2. `git remote get-url origin` must end with `Find-Your-Job-With-AI-Public.git`;
   the worktree must be on a detached HEAD descending from `origin/main`. Otherwise stop and report.
3. `git status --short` — do not overwrite changes you did not make.
4. Never touch `data/`, `.env*`, `config/*.local.yaml`, `logs/`, `.cache/`; tests use temporary
   databases; never read the personal profile.
5. Never push, never create branches, never force-push, never comment on or close issues — the
   orchestrator pushes to `main` after the final review.
6. Python: `D:/fyjc/Scripts/python.exe` if it exists, else `python`. That venv has an editable
   install of another checkout, so always run `python -m pytest` with the worktree as the
   current directory, and confirm once that `python -c "import src;print(src.__file__)"` prints
   a path inside the worktree. Write files with LF (`git ls-files --eol <file>` must show
   `i/lf` after staging). Locally, `core.autocrlf=true` makes the v1-fixture hash tests in
   `tests/test_upgrade_config_migration.py` fail in every worktree; that is not a regression.

## Mode `plan`

1. Read the issue and comments (`gh issue view <n> --comments --repo ItackFPS/Find-Your-Job-With-AI-Public`).
2. Reproduce: a failing test, a small script in the scratchpad, or a precise reading of the code
   path. Record the exact command and output.
3. Trace to the root cause (`file:line`). Check callers/consumers of anything you would change.
4. Check `origin/main` history for an existing fix and other open issues touching the same code.
5. Classify: bug, security, performance, UI/UX, feature, architecture, docs, duplicate,
   already fixed, invalid/cannot reproduce. Estimate severity, complexity, regression risk.
6. If an owner decision is needed and not confirmed, do not guess: list the question, why it
   matters, options, and your recommendation in the plan's "Owner decisions needed" section and
   stop.
7. Write the plan file with exactly these sections:
   Problem statement · Evidence (commands + output) · Root cause · Classification & severity ·
   Proposed solution · Files/components affected · Required changes · Tests to add or modify
   (names + what they assert, which fail before the fix) · Migration / compatibility ·
   Regression risks · Acceptance criteria · Owner decisions needed (or "none") · Out of scope /
   follow-ups.
   Trivial changes: same headings, one line each.
8. Return: plan path, classification, and whether owner decisions block it.

## Mode `revise`

Address every required change in the verdict, or explain with evidence why one is wrong. Append
a "Revision N" section listing each verdict item and how it was handled. Do not delete earlier
content.

## Mode `implement`

1. Implement only the approved plan. If the code proves the plan wrong, stop, write a
   "Findings during implementation" section in the plan, and return `PLAN_INVALID` — do not
   continue on an outdated plan.
2. Bugs: write the regression test first and show it fails; then the minimal fix; then show it
   passes.
3. Run the targeted tests, then `python -m pytest -m "not network" -q` when the change touches
   shared code or risk is not low; frontend changes: `npm run lint`, `npx tsc -b`, `npm test`
   in `frontend/`. `ruff check` / `mypy` are advisory: report new findings in touched lines only.
4. Never skip, xfail, deselect or weaken a test. A failure unrelated to the change: report it
   with evidence.
5. Commit per CLAUDE.md §11.5 (Conventional Commits, explicit paths, tests with the change),
   with `Closes #<n>` in the last commit's body. Include the plan file in the commits. Do not edit `ISSUE_REGISTRY.md`, `ISSUE_DECISIONS.md`
   or `AUTOMATION_LOG.md` — the orchestrator owns them (avoids conflicts between issues).
6. Return: commits (sha + subject), exact test commands with results, deviations from the plan,
   anything not tested.
