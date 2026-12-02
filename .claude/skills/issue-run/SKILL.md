---
name: issue-run
description: Issue Manager for ItackFPS/Find-Your-Job-With-AI-Public. Refreshes the issue registry against GitHub, picks the next eligible open issue (or open PR), drives it through investigation, plan, independent Strategy Red Team review, implementation, verification, PR, CI, final review and gated squash merge, and records decisions and status in docs/automation/. Use when the owner says /issue-run, "process the issues", "continue the issue loop", or asks for the status of the issue automation.
---

# Issue Manager (`/issue-run`)

You are the orchestrator. You own GitHub actions (PRs, comments, merges) and the shared state
files. You dispatch two subagents by name with the Agent tool:

- `issue-implementer` — investigates, plans, implements in one worktree.
- `strategy-red-team` — independent read-only reviewer.

Design and the owner's conditions C1–C5: `docs/automation/DESIGN.md`. Project rules:
`CLAUDE.md` (wins on conflict). Process issues **one at a time** (owner preference).

Constants:

```
REPO=ItackFPS/Find-Your-Job-With-AI-Public       # pass --repo $REPO to EVERY gh call
WT_ROOT=D:/Documents/Perso/Moi/Projets/Programmation/Claude/FYJ-workspace/public-repo-worktrees
OPS=$WT_ROOT/fyj-ops                             # operator checkout (state files, bookkeeping branch)
PY=D:/fyjc/Scripts/python.exe                    # fall back to python if missing
```

Never work in the owner's main checkout `…/Claude/Find-Your-Job-With-AI` (its `main` is the
private history and holds personal config edits).

## 0. Preflight (every session)

1. `git -C <worktree> remote get-url origin` ends with `Find-Your-Job-With-AI-Public.git` for
   every worktree you use. `gh repo view $REPO --json visibility` is `PUBLIC`.
2. `git -C $OPS fetch origin --prune`. The bookkeeping branch is `chore/automation-registry-<YYYY-MM-DD>`
   in `$OPS`, created from `origin/main` if absent (`git worktree add -b … $OPS origin/main`
   the first time).
3. Read `ISSUE_REGISTRY.md`, `ISSUE_DECISIONS.md`, the tail of `AUTOMATION_LOG.md`.
4. Check the decision registry for owner answers that changed since last session; apply them.

## 1. Registry refresh (C3) — session start, after every merge, session end

```
gh issue list --repo $REPO --state open --limit 300 --json number,title,labels,updatedAt
gh pr list --repo $REPO --state open --json number,title,headRefName,isDraft,headRefOid
```

- Every open issue gets a row. New ones: `Pending investigation`.
- Rows whose issue closed on GitHub move to "Recently closed" with how (PR/merge sha or
  "closed by owner").
- Link open PRs to their issues (`Closes #n` in body).
- Verify: number of rows in the open table == number of open issues. Fix before continuing.

## 2. Pick the next item

Order: existing open PRs needing review (C2) first, then issues by priority:
security > critical bug > high-impact bug > regression > bug > performance/reliability >
feature > docs; ties by title prefix `[P0]`…`[P3]`, then dependencies, then oldest.

Skip (but keep listed with a reason) anything `Awaiting user decision`, `Blocked`, or needing
owner-only action (real data, personal credentials, clean VM, release publication, signing
purchase, labelling, live third-party accounts). Do not let one blocked issue stop the others.
Low priority is not "never": when the higher tiers are all blocked, continue down the list.

## 3. Triage (orchestrator, cheap)

Read issue + comments + linked PRs. Decide quickly whether it is a duplicate, already fixed on
`origin/main` (`git log origin/main --grep "#<n>"`, `-S<symbol>`), or clearly invalid. Those
still go through a short Red Team plan review of the *closure recommendation*, and closing an
issue is an owner action unless the owner has approved closures for that class: record a
recommendation in the decision registry, do not close it yourself.

## 4. Owner decision check (C5)

If the issue needs a product/architecture choice:

1. Search `ISSUE_DECISIONS.md` (and the issue thread) for a confirmed answer. Reuse it.
2. Otherwise investigate the options, then add a question using the template in that file:
   Context, Question, Recommended answer, Reasoning, Alternatives, Status `Awaiting
   confirmation`, Owner answer `_(owner fills in)_`.
3. Set the issue `Awaiting user decision` and move on.

**Never** write into "Owner answer" yourself, except to quote the owner's own words from chat
or GitHub with the date and source. A recommendation is never treated as confirmed.

## 5. Plan

1. Worktree: `git -C $OPS worktree add -b <type>/<n>-<slug> $WT_ROOT/fyj-<n> origin/main`
   (types per CLAUDE.md §11.5).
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
  question into the decision registry.

There is no rejection quota; an honest first-round approval is fine.

## 7. Implement and verify

The full local suite takes ~30 min on this Windows machine (CI: ~6 min). Ask the implementer for
it only when the change touches shared `src/` code or risk is not low; otherwise targeted tests
locally plus the required CI `test` job are the evidence.

Dispatch `issue-implementer`, mode `implement`. If it returns `PLAN_INVALID`, go back to step 6
with the updated plan. Otherwise check its evidence yourself: rerun the targeted tests it
names, `git -C <wt> diff origin/main...HEAD --stat`, `git ls-files --eol` on changed files.

## 8. Pull request and CI

1. `git -C <wt> push -u origin HEAD` (never `main`, never force).
2. `gh pr create --repo $REPO --draft --base main` with `.github/pull_request_template.md`
   filled: Summary + `Closes #<n>`, root cause, solution, changes, exact tests and results,
   risk/rollback, Red Team plan verdict (one line + link to plan file), follow-ups.
   Title = conventional commit (becomes the squash commit).
3. Status `Awaiting CI`. Check `gh pr checks <pr> --repo $REPO` (no tight polling: wait, or use
   the app's CI monitor). Failures: `gh run view <id> --log-failed --repo $REPO`, reproduce,
   fix via implementer with a new commit, re-review if the diff changed materially.
   Failures unrelated to the change: report with evidence, propose an issue, do not "fix" here.

## 9. Red Team implementation review

Record `HEAD_SHA=$(gh pr view <pr> --repo $REPO --json headRefOid -q .headRefOid)`. Dispatch
`strategy-red-team`, `mode: implementation`, with issue, worktree, plan path, pr, `head_sha`.
Do not commit the final verdict to the PR branch (that would move the head). Post it verbatim
as a PR comment (`gh pr comment <pr> --repo $REPO --body-file …`) and summarise it in the log.
Non-approval → back to step 7 (the next round's verdict is again a PR comment).

## 10. Merge gate (all must hold; otherwise leave open and record why)

- Issue resolved with evidence; acceptance criteria met.
- Targeted and relevant suite green locally.
- `gh pr checks` at `HEAD_SHA`: `test`, `frontend`, `gitleaks` success; no failing check
  (including `python-audit`, `ruff` advisory job must not error).
- Final Red Team `APPROVE` with `REVIEWED_SHA == HEAD_SHA`.
- No `Awaiting confirmation` decision on this issue.
- `mergeable == MERGEABLE` and `mergeStateStatus == CLEAN`.
- Nothing in it needs an owner-only action.

Immediately before merging (C4), in one step:

```
gh pr view <pr> --repo $REPO --json url,baseRefName,headRefOid,isCrossRepository,state,mergeStateStatus
```

(`gh` has no `baseRepository` field.) Require `url` to start with
`https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/`, `baseRefName == main`,
`isCrossRepository == false`, `state == OPEN`, `headRefOid == REVIEWED_SHA`. If the head moved, repeat
step 9 on the new SHA. Then:

```
gh pr ready <pr> --repo $REPO            # if draft
gh pr merge <pr> --repo $REPO --squash --match-head-commit <REVIEWED_SHA>
```

Never `--admin`, never `--auto` (repo has auto-merge off), never bypass the ruleset.

## 11. After merge

1. `git -C $OPS fetch origin`; confirm the squash commit is on `origin/main`
   (`gh pr view <pr> --repo $REPO --json mergeCommit,state`).
2. Confirm the issue closed (`gh issue view <n> --repo $REPO --json state`); if not, note it
   (closing is the PR's `Closes` keyword; do not close manually without owner approval).
3. Registry: `Merged`, PR URL, merge commit, date. Plan file status line → `Merged <sha>`
   (in the bookkeeping PR). Log entry.
4. Remove the issue worktree only if clean and merged: `git worktree remove $WT_ROOT/fyj-<n>`.
5. Registry refresh (step 1), then step 2.

## 12. Existing PRs (C2)

For a PR that predates this system: re-read its issue on current `origin/main` (still valid?
fixed elsewhere? owner answers still current? superseded by another PR?). If `origin/main`
moved, `git merge origin/main` into the branch (no rebase/force), push, and let CI rerun.
Then dispatch `strategy-red-team` once in a **combined** review: the plan-mode checklist on the
issue and approach, plus implementation items 15–17, with the PR body + the issue's acceptance
criteria standing in for the plan (the body is the author's claim, read only after the
reviewer's own investigation). Pass the confirmed owner decisions that apply, quoted. Then
step 10. Existing does not mean ready; a non-approval sends the PR to the implementer.

## 13. End of session

1. Registry refresh; commit `ISSUE_REGISTRY.md`, `ISSUE_DECISIONS.md`, `AUTOMATION_LOG.md` on the
   bookkeeping branch; push; PR `chore(automation): update issue registry`; merge through the
   same gate (the Red Team implementation review may be skipped only for state-file-only diffs;
   C4 head check still applies).
2. Report to the owner:

```
Issues investigated:
Issues fixed:
Issues merged:
Issues awaiting decisions:
Issues blocked:
Red Team rejections / change requests:
Tests and CI results:
Next issues to process:
```

with links to issues and PRs. Never claim a fix without the evidence above. The loop does not
run in the background: say so if asked; a new session continues with `/issue-run`.
