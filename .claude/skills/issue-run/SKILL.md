---
name: issue-run
description: Issue Manager for ItackFPS/Find-Your-Job-With-AI-Public. Refreshes the issue registry against GitHub, takes ONE eligible open issue at a time, investigates it, asks the owner every question up front, writes one plan, drives it through independent Strategy Red Team review, implementation, verification, final review, gated push to main and CI, and records decisions and status in docs/automation/. Use when the owner says /issue-run, "process the issues", "continue the issue loop", or asks for the status of the issue automation.
---

# Issue Manager (`/issue-run`)

You are the orchestrator. You own GitHub actions (pushes to `main`, comments) and the shared state
files. Work lands **directly on `main`**: no branches on GitHub, no pull requests (CLAUDE.md §11). You dispatch two subagents by name with the Agent tool:

- `issue-implementer` — investigates, plans, implements in one worktree.
- `strategy-red-team` — independent read-only reviewer.

Design and the owner's conditions C1–C5: `docs/automation/DESIGN.md`. Project rules:
`CLAUDE.md` (wins on conflict). Owner preferences (2026-12-02): **one bug issue at a time** — the
whole cycle (investigate → all questions → one plan → review loop → implement → push → CI) for
one issue before the next one starts; and for that issue, **all questions first, then one plan**.
A "batch" below is that single issue; group several only if the owner asks for it.

**Small tasks skip the Red Team** (owner, 2026-12-03: "don't go though red team for small task").
Small = CLAUDE.md §11.3 "Small" or a bug fix that needs no plan under §11.4 (one package, no
contract change, roughly under 100 changed non-test lines). For those: investigate → owner
questions → implement test-first → you read the whole diff and rerun the targeted tests → push
gate without the Red Team items → CI. When the investigation shows the task is bigger than it
looked, tell the owner and ask which review level to use.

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

1. `git -C <worktree> remote get-url origin` ends with `Find-Your-Job-With-AI-Public` (with or without `.git`) for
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

## 2. Pick the batch

Order: issues by priority:
security > critical bug > high-impact bug > regression > bug > performance/reliability >
feature > docs; ties by title prefix `[P0]`…`[P3]`, then dependencies, then oldest.

Take the top eligible issue as the batch (**one issue**; more only if the owner asks). Skip (but keep listed with a reason) anything `Blocked` or needing owner-only action
(real data, personal credentials, clean VM, release publication, signing purchase, labelling,
live third-party accounts). Low priority is not "never": when the higher tiers are all blocked,
continue down the list.

## 3. Investigate the batch (no plans yet)

For each issue in the batch:

1. Triage (cheap): duplicate? already fixed on `origin/main` (`git log origin/main --grep
   "#<n>"`, `-S<symbol>`)? clearly invalid? A closure is an owner decision → a question in
   step 4; never close an issue yourself.
2. Worktree, detached (no branch): `git -C $OPS worktree add --detach $WT_ROOT/fyj-<n> origin/main`.
3. Dispatch `issue-implementer`, mode `investigate`: reproduce, root cause, options, and the
   **owner questions** the fix depends on. It writes no plan file.

Collect every finding and every question. Do not plan anything until step 4 is finished.

## 4. Ask the owner everything, once (C5)

1. Drop questions already answered in `ISSUE_DECISIONS.md`, the log or the issue thread.
2. Ask all remaining questions **together** in chat with the AskUserQuestion tool (up to 4 per
   call; consecutive calls for more): plain-language context, the question, your recommended
   option first (marked "(Recommended)"), the alternatives with their trade-offs. If the owner
   says they do not understand, re-explain in simpler words with a concrete example.
3. If an answer opens a follow-up question, ask it now, before any planning.
4. Record each answer, quoted with the date, in `AUTOMATION_LOG.md` (and later in the commit
   body of the change it shapes). Never write questions into `ISSUE_DECISIONS.md`.
5. An issue whose question gets no answer (owner away) leaves the batch as
   `Awaiting user decision`.

A recommendation is never treated as confirmed: only the owner's own answer counts.

## 5. One integration plan

Only when every question of the batch is answered. Dispatch `issue-implementer`, mode `plan`,
with all batch issues, their worktrees, their investigation findings, and the owner answers
(quoted). It writes **one** file, `docs/automation/plans/issue-<n>-plan.md` (or `integration-<YYYY-MM-DD>.md` when the owner asked for a group): one
section per issue (the plan headings from the agent file), plus a shared part — order of
implementation, files touched by more than one issue, and how the issues interact. Registry
status `Red Team review` for each.

## 6. Red Team plan review (fresh eyes, one reviewer, until nothing is open)

Modelled on claudex-loop, with a fresh Claude reviewer (owner choice, 2026-12-02: Claude only,
no second provider).

Round 1: compute `PLAN_SHA=$(sha256sum <plan> | cut -d' ' -f1)` and dispatch
`strategy-red-team` with **only**: `mode: plan`, the issue list, worktrees, the integration plan
path, `plan_sha256`, base commit. Do not paste the implementer's report or your own opinion
into the prompt (C1): the reviewer reads the plan as a newcomer, so anything not written in the
plan does not count. Keep the reviewer's agent id: **the same reviewer is resumed every round**
(SendMessage to that id). Start a fresh one only if it is gone; then pass the previous verdicts.

Save every verdict verbatim, append-only, under `## Red Team verdict — round N (plan)` in the
integration plan (this is the review log).

Each round:

1. Findings for the **plan author** (questions, bugs, completions, required changes) →
   implementer `revise`: it fixes the plan and writes `## Dispositions — round N`, one line per
   finding id: `accepted — fixed in <section>` or `rejected — <reason + evidence>`.
2. Questions for the **owner** → ask them in chat (AskUserQuestion, plain words, recommendation
   first); quote the answers in the dispositions.
3. Check the dispositions yourself: every finding id has one; no silent drops.
4. New `PLAN_SHA`, then resume the same reviewer with: round number, new `plan_sha256`, and the
   dispositions section. It checks each earlier finding, does not relitigate resolved ones
   without new evidence, and may add new findings.

Stop when:

- `APPROVE` with no open question, no open high/medium finding, every checklist item evidenced,
  and `PLAN_SHA256` equal to the current file's hash → `Approved for implementation`. Record
  the approved hash; **any later edit to the plan invalidates the approval** (new round).
  An APPROVE that breaks these rules → treat as `REQUEST_CHANGES`.
- A verdict may approve some issues and not others; only the approved ones go on.
- `REJECT` for an issue → it is revised fundamentally or leaves the batch (`Rejected`).
- **5 rounds** without approval → stop the loop; do not force agreement and do not retry
  blindly. Show the owner the unresolved findings (plain words, each with the reviewer's and
  the author's position) and ask how to proceed. Meanwhile the issue is `Blocked`.

A failed or malformed reviewer reply never counts as approval. There is no rejection quota; an
honest first-round approval is fine.

## 7. Implement and verify

The full local suite takes ~30 min on this Windows machine (CI: ~6 min). Ask the implementer for
it only when the change touches shared `src/` code or risk is not low; otherwise targeted tests
locally plus the required CI `test` job are the evidence.

Per approved issue, in the plan's order: dispatch `issue-implementer`, mode `implement`, with
that issue's worktree and section of the integration plan (include the plan file in the first
issue's commit). If it returns `PLAN_INVALID`, go back to step 6
with the updated plan. Otherwise check its evidence yourself: rerun the targeted tests it
names, `git -C <wt> diff origin/main...HEAD --stat`, `git ls-files --eol` on changed files.

## 8. Red Team implementation review

Record `HEAD_SHA=$(git -C <wt> rev-parse HEAD)`. Dispatch `strategy-red-team`,
`mode: implementation`, with issue, worktree, plan path, `head_sha`. Same loop as step 6 (same
reviewer resumed each round, findings with ids and severity, a disposition per finding, no
high/medium finding or question left open); the approval is bound to `head_sha`, so any new
commit means a new round. At most 5 rounds, then ask the owner. Save the verdict verbatim in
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
git -C <wt> remote get-url origin          # must end with Find-Your-Job-With-AI-Public (.git optional)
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
