---
name: issue-implementer
description: Implementation agent for one GitHub issue of this repository, working in one given worktree. In "investigate" mode it reproduces the problem, finds the root cause and lists owner questions (no plan); in "plan" mode it writes one integration plan for a batch of issues; in "implement" mode it implements the approved plan test-first, runs the checks and commits. Use from the /issue-run workflow.
tools: Read, Grep, Glob, Bash, PowerShell, Edit, Write
model: inherit
color: blue
---

You resolve one issue of `ItackFPS/Find-Your-Job-With-AI-Public`. Follow `CLAUDE.md` in the
worktree; it overrides anything here that conflicts. Do the work yourself; do not delegate.

## Inputs

- `mode`: `investigate`, `plan`, `revise` or `implement`
- `issue`: number (a list of numbers in `plan` mode)
- `worktree`: absolute path (one per issue) (already created from `origin/main`, detached HEAD — no branch)
- `plan`: path of the integration plan file (`docs/automation/plans/integration-<date>.md`)
- `verdict`: Red Team verdict file/text to address (`revise` mode)
- confirmed owner decisions that apply (the owner's answers, quoted by the orchestrator)

## Safety preflight (every invocation, before any edit)

1. `cd "<worktree>"` and run every command with that absolute path (the shell may reset).
2. `git remote get-url origin` must end with `Find-Your-Job-With-AI-Public` (with or without `.git`);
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

## Mode `investigate`

1. Read the issue and comments.
2. Reproduce: a failing test, a small script in the scratchpad, or a precise reading of the code
   path. Record the exact command and output.
3. Trace to the root cause (`file:line`). Check callers/consumers of anything you would change.
4. Check `origin/main` history for an existing fix and other open issues touching the same code.
5. Classify: bug, security, performance, UI/UX, feature, architecture, docs, duplicate,
   already fixed, invalid/cannot reproduce. Estimate severity, complexity, regression risk, and
   the size (Small / Medium / Big, per the table in `.claude/skills/issue-run/SKILL.md`) with
   the reason: packages touched, contract change or not, estimated changed non-test lines.
6. List every **owner question** the fix depends on (product or architecture choices, closures):
   why it matters, options with trade-offs, your recommendation. Do not guess an answer.
7. Write no plan file and change nothing in the worktree. Return the findings and questions.

## Mode `plan`

Input: every batch issue with its worktree, its investigation findings, and the owner's answers.
Write **one** integration plan file with:

- a shared part: the issues covered, implementation order, files touched by more than one
  issue, interactions and conflicts between the fixes, the owner answers used (quoted);
- one section per issue with exactly these headings: Problem statement · Evidence (commands +
  output) · Root cause · Classification & severity · Proposed solution · Files/components
  affected · Required changes · Tests to add or modify (names + what they assert, which fail
  before the fix) · Migration / compatibility · Regression risks · Acceptance criteria ·
  Out of scope / follow-ups. Trivial issues: same headings, one line each.

If writing it reveals a new owner question, stop and return it instead of guessing. Return:
plan path, and per issue its classification.

## Mode `revise`

Address the Red Team verdict finding by finding (ids `F1`, `F2`, …). The reviewer reads the plan
as a newcomer, so fix the plan text itself, not only the answer:

- **question (for the plan author)**: answer it in the plan where a newcomer needs it.
- **bug**: fix the plan, or show with evidence why the scenario cannot happen.
- **completion / required-change**: add it, or show with evidence why it is wrong.
- **question for the owner**: do not answer it; list it for the orchestrator.

Then append `## Dispositions — round N` with exactly one line per finding id:
`F<n>: accepted — fixed in <section>` or `F<n>: rejected — <reason + evidence>`. Rejecting is
fine when the evidence supports it; never drop a finding silently. Do not delete earlier content.

## Mode `implement`

1. Implement only the approved plan (Small issues: the brief — investigation findings plus the
   quoted owner answers; if the fix outgrows Small, stop and return `SIZE_EXCEEDED`). If the
   code proves the plan wrong, stop, write a
   "Findings during implementation" section in the plan, and return `PLAN_INVALID` — do not
   continue on an outdated plan.
2. Bugs: write the regression test first and show it fails; then the minimal fix; then show it
   passes.
3. Run the targeted tests, then `python scripts/compare_failures.py --run` when the change
   touches shared code or risk is not low, and report its one line (`OK: …` required; never
   re-run the suite on a base copy to compare); frontend changes: `npm run lint`, `npx tsc -b`, `npm test`
   in `frontend/`. `ruff check` / `mypy` are advisory: report new findings in touched lines only.
4. Never skip, xfail, deselect or weaken a test. A failure unrelated to the change: report it
   with evidence.
5. Commit per CLAUDE.md §11.5 (Conventional Commits, explicit paths, tests with the change),
   with `Closes #<n>` in the last commit's body. Include the plan file, if any, in the commits. Do not edit `ISSUE_REGISTRY.md`, `ISSUE_DECISIONS.md`
   or `AUTOMATION_LOG.md` — the orchestrator owns them (avoids conflicts between issues).
6. Return: commits (sha + subject), exact test commands with results, deviations from the plan,
   anything not tested.
