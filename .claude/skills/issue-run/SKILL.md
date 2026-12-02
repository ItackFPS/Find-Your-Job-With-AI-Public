---
name: issue-run
description: Issue Manager for ItackFPS/Find-Your-Job-With-AI-Public. Refreshes the issue registry against GitHub, picks the next eligible open issue, drives it through investigation, plan, independent Strategy Red Team review, implementation, verification, final review, gated push to main and CI, and records decisions and status in docs/automation/. Use when the owner says /issue-run, "process the issues", "continue the issue loop", or asks for the status of the issue automation.
---

# Issue Manager (`/issue-run`)

You are the orchestrator. You own GitHub actions (pushes to `main`, comments) and the shared state
files. Work lands **directly on `main`**: no branches on GitHub, no pull requests (CLAUDE.md §11). You dispatch two subagents by name with the Agent tool:

- `issue-implementer` — investigates, plans, implements in one worktree.
- `strategy-red-team` — independent read-only reviewer.

Design and the owner's conditions C1–C5: `docs/automation/DESIGN.md`. Project rules:
`CLAUDE.md` (wins on conflict). Process issues **one at a time** (owner preference).

Constants:

```
REPO=ItackFPS/Find-Your-Job-With-AI-Public       # pass --repo $REPO to EVERY gh call
WT_ROOT=D:/Documents/Perso/Moi/Projets/Programmation/Claude/FYJ-workspace/public-repo-worktrees
OPS=$WT_ROOT/fyj-ops                             # operator checkout (state files), detached at origin/main
PY=D:/fyjc/Scripts/python.exe                    # fall back to python if missing
```

Never work in the owner's main checkout `…/Claude/Find-Your-Job-With-AI` (its `main` is the
private history and holds personal config edits).

## 0. Preflight (every session)

1. `git -C <worktree> remote get-url origin` ends with `Find-Your-Job-With-AI-Public.git` for
   every worktree you use. `gh repo view $REPO --json visibility` is `PUBLIC`.
2. `git -C $OPS fetch origin --prune && git -C $OPS checkout --detach origin/main` (create it
   the first time with `git worktree add --detach $OPS origin/main`). Never create branches.
3. Read `ISSUE_REGISTRY.md`, `ISSUE_DECISIONS.md`, the tail of `AUTOMATION_LOG.md`.
4. `ISSUE_DECISIONS.md` holds only past confirmed answers (read-only history); new questions go
   to the owner in chat (step 4).

## 1. Registry refresh (C3) — session start, after every push, session end

```
gh issue list --repo $REPO --state open --limit 300 --json number,title,labels,updatedAt
```

- Every open issue gets a row. New ones: `Pending investigation`.
- Rows whose issue closed on GitHub move to "Recently closed" with how (commit sha on `main`
  or "closed by owner").
- Verify: number of rows in the open table == number of open issues. Fix before continuing.

## 2. Pick the next item

Order: issues by priority:
security > critical bug > high-impact bug > regression > bug > performance/reliability >
feature > docs; ties by title prefix `[P0]`…`[P3]`, then dependencies, then oldest.

Skip (but keep listed with a reason) anything `Awaiting user decision`, `Blocked`, or needing
owner-only action (real data, personal credentials, clean VM, release publication, signing
purchase, labelling, live third-party accounts). Do not let one blocked issue stop the others.
Low priority is not "never": when the higher tiers are all blocked, continue down the list.

## 3. Triage (orchestrator, cheap)

Read issue + comments. Decide quickly whether it is a duplicate, already fixed on
`origin/main` (`git log origin/main --grep "#<n>"`, `-S<symbol>`), or clearly invalid. Those
still go through a short Red Team plan review of the *closure recommendation*, and closing an
issue is an owner action unless the owner has approved closures for that class: record a
recommendation and ask the owner in chat (step 4), do not close it yourself.

## 4. Owner decision check (C5)

If the issue needs a product/architecture choice:

1. Search `ISSUE_DECISIONS.md`, the log and the issue thread for a confirmed answer. Reuse it.
2. Otherwise investigate the options, then **ask the owner right away in chat** with the
   AskUserQuestion tool: short context, the question, your recommended option first (marked
   "(Recommended)"), the alternatives with their trade-offs. Do not write the question into
   `ISSUE_DECISIONS.md`.
3. Use the owner's answer immediately and record it, quoted with the date, in
   `AUTOMATION_LOG.md` and in the commit body of the change it shapes.
4. If no answer comes (the owner is away), set the issue `Awaiting user decision` and move on.

A recommendation is never treated as confirmed: only the owner's own answer counts.

## 5. Plan

1. Worktree, detached (no branch): `git -C $OPS worktree add --detach $WT_ROOT/fyj-<n> origin/main`.
2. Dispatch `issue-implementer`, mode `plan`, with: issue, worktree, plan path
   `docs/automation/plans/issue-<n>-plan.md`, and the confirmed decisions that apply (quoted).
3. If it reports blocking owner decisions → step 4.
4. Registry status `Red Team review`.

## 6. Red Team plan review

Dispatch `strategy-red-team` with **only**: `mode: plan`, issue, worktree, plan path, base
commit (`git -C <wt> rev-parse HEAD`), and paths of previous verdicts. Do not paste the
implementer's report or your own opinion into the prompt (C1).

Save the verdict verbatim under a `## Red Team verdict — round N (plan)` heading appended to
the plan file.

- `APPROVE` with every checklist item evidenced → `Approved for implementation`.
- An approval with missing evidence → treat as `REQUEST_CHANGES` ("evidence missing for items …").
- `REQUEST_CHANGES` / `ALTERNATIVE` → implementer `revise`, then review again.
- `REJECT` → implementer revises fundamentally, or the issue goes to `Rejected` /
  `Awaiting user decision` with the Red Team's reasoning.
- After 3 rounds without approval → `Blocked`; write the disagreement into the plan and a
  question to the owner in chat (step 4).

There is no rejection quota; an honest first-round approval is fine.

## 7. Implement and verify

The full local suite takes ~30 min on this Windows machine (CI: ~6 min). Ask the implementer for
it only when the change touches shared `src/` code or risk is not low; otherwise targeted tests
locally plus the required CI `test` job are the evidence.

Dispatch `issue-implementer`, mode `implement`. If it returns `PLAN_INVALID`, go back to step 6
with the updated plan. Otherwise check its evidence yourself: rerun the targeted tests it
names, `git -C <wt> diff origin/main...HEAD --stat`, `git ls-files --eol` on changed files.

## 8. Red Team implementation review

Record `HEAD_SHA=$(git -C <wt> rev-parse HEAD)`. Dispatch `strategy-red-team`,
`mode: implementation`, with issue, worktree, plan path, `head_sha`. Save the verdict verbatim in
`AUTOMATION_LOG.md` (copied into the plan file under `## Red Team verdict — round N
(implementation)` with the bookkeeping commit), never as a commit on the change itself (that
would move the head). Non-approval → back to step 7.

## 9. Push gate (all must hold; otherwise do not push and record why)

- Issue resolved with evidence; acceptance criteria met.
- Targeted and relevant suite green locally.
- Final Red Team `APPROVE` with `REVIEWED_SHA == HEAD_SHA`.
- No unanswered owner question on this issue.
- Nothing in it needs an owner-only action.
- The last commit's body contains `Closes #<n>` (GitHub closes the issue on push to `main`).

Immediately before pushing (C4):

```
git -C <wt> remote get-url origin          # must end with Find-Your-Job-With-AI-Public.git
git -C <wt> rev-parse HEAD                  # must equal REVIEWED_SHA
git -C <wt> fetch origin
git -C <wt> merge-base --is-ancestor origin/main HEAD   # main has not moved
git -C <wt> push origin HEAD:main           # never --force
```

If `origin/main` moved: `git -C <wt> rebase origin/main` (only these unpushed commits), rerun
the targeted tests. A conflict or a changed diff means a new step 8 on the new SHA; a clean
rebase with identical `git range-diff` output may be pushed. A rejected push (main moved
again) → repeat this step. Never force-push `main`.

## 10. CI on main

Check the runs for the pushed commit (`gh run list --repo $REPO --branch main --commit <sha>`).
No tight polling: wait, or use the app's CI monitor. Required: `test`, `frontend`, `gitleaks`
success; `python-audit` and `ruff` must not error. On failure:
`gh run view <id> --log-failed --repo $REPO`, reproduce, fix forward immediately via the
implementer with a new commit (same push gate), or `git revert` the commit if a fix is not
quick. Failures unrelated to the change: report with evidence, propose an issue.

## 11. After push

1. Confirm the commit is on `origin/main` and the issue closed
   (`gh issue view <n> --repo $REPO --json state`); if not, note it (do not close manually
   without owner approval).
2. Registry: `Done`, commit sha, date. Plan file status line → `Done <sha>` (with the
   bookkeeping commit). Log entry.
3. Remove the issue worktree if clean: `git worktree remove $WT_ROOT/fyj-<n>`.
4. Registry refresh (step 1), then step 2.

## 12. Leftover branches or PRs

Any open PR or extra remote branch is old work: re-read its issue on current `origin/main`
(still valid? fixed elsewhere? superseded?). If still wanted, bring it onto `main` through
steps 6–10 (combined Red Team review, push gate). Otherwise report it to the owner; do not
merge it blindly.

## 13. End of session

1. Registry refresh; in `$OPS` (detached at a fresh `origin/main`) commit `ISSUE_REGISTRY.md`,
   `AUTOMATION_LOG.md` and plan status lines as
   `chore(automation): update issue registry`, and `git push origin HEAD:main` (no Red Team
   review needed for state-file-only diffs; never force).
2. Report to the owner:

```
Issues investigated:
Issues fixed:
Issues pushed to main:
Issues awaiting decisions:
Issues blocked:
Red Team rejections / change requests:
Tests and CI results:
Next issues to process:
```

with links to issues and commits. Never claim a fix without the evidence above. The loop does not
run in the background: say so if asked; a new session continues with `/issue-run`.
