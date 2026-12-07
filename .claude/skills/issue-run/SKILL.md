---
name: issue-run
description: Issue Manager for ItackFPS/Find-Your-Job-With-AI-Public. Refreshes the issue registry against GitHub, batches small issues and takes medium or big ones one at a time, investigates, asks the owner every question up front, sizes each issue, plans and drives it through Strategy Red Team review scaled to its size, implementation, verification, final review, gated push to main and CI, and records decisions and status in docs/automation/. Use when the owner says /issue-run, "process the issues", "continue the issue loop", or asks for the status of the issue automation.
---

# Issue Manager (`/issue-run`)

You are the orchestrator. You own GitHub actions (pushes to `main`, comments) and the shared state
files. Work lands **directly on `main`**: no branches on GitHub, no pull requests (CLAUDE.md §11). You dispatch two subagents by name with the Agent tool:

- `issue-implementer` — investigates, plans, implements in one worktree.
- `strategy-red-team` — independent read-only reviewer.

Design and the owner's conditions C1–C5: `docs/automation/DESIGN.md`. Project rules:
`CLAUDE.md` (wins on conflict). Always **all questions first, then the plan**.

**Review scales with size** (owner, 2026-12-03 and 2026-12-04; design
`docs/superpowers/specs/2026-12-04-issue-run-faster-design.md`, in git history):

| Size | Definition | Plan + Red Team plan review | Red Team implementation review |
|---|---|---|---|
| Small | CLAUDE.md §11.3 "Small", or one package, no contract change, < ~100 changed non-test lines | no plan file, no review | none |
| Medium | 1–2 packages, no contract change, ~100–300 lines | plan; 1 round, at most 2; only high severity blocks | none |
| Big | any §11.4 trigger: contract change, several pipeline stages, > ~300 lines | plan; full loop, at most 5 rounds | full loop, at most 5 rounds |

Without an implementation review, you read the whole diff and rerun the targeted tests yourself.
State each issue's size (with the reason) in the question round; the owner may change it. Work
that outgrows its size → stop, tell the owner, ask which level to use.

**Batching** (owner, 2026-12-04): all eligible Small issues form one batch — investigated
together, their questions asked in one round, then implemented and pushed one at a time (each
through steps 7, 9, 10). Medium and Big issues: one issue per batch.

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

## 1. Registry refresh (C3) — session start and session end

In `$OPS`: `$PY scripts/registry_refresh.py`. It adds new open issues (`Pending investigation`),
moves closed ones to "Recently closed", keeps every other row as written, and refuses to write if
the open-table rows would not equal the open issues. Read its one summary line; on exit 1 fix the
cause before continuing. Afterwards, edit "How it closed" for moved rows (commit sha or "closed
by owner") and the status cells of issues you worked on.

## 2. Pick the batch

Order: issues by priority:
security > critical bug > high-impact bug > regression > bug > performance/reliability >
feature > docs; ties by title prefix `[P0]`…`[P3]`, then dependencies, then oldest.

Take the top eligible issue. If it looks Small, the batch is every eligible issue that looks
Small (resized after investigation); otherwise the batch is that one issue. Skip (but keep listed with a reason) anything `Blocked` or needing owner-only action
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
   **owner questions** the fix depends on, and its **size** (Small / Medium / Big, with the
   reason). It writes no plan file. Investigations of a Small batch may run in parallel.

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

## 5. One integration plan (Medium and Big)

Small issues skip steps 5–6 and 8: go to step 7 with the investigation findings and the quoted
owner answers as the brief. For Medium and Big, only when every question is answered. Dispatch `issue-implementer`, mode `plan`,
with all batch issues, their worktrees, their investigation findings, and the owner answers
(quoted). It writes **one** file, `docs/automation/plans/issue-<n>-plan.md` (or `integration-<YYYY-MM-DD>.md` when the owner asked for a group): one
section per issue (the plan headings from the agent file), plus a shared part — order of
implementation, files touched by more than one issue, and how the issues interact. Registry
status `Red Team review` for each (Medium and Big).

## 6. Red Team plan review (fresh eyes, one reviewer, until nothing is open)

Modelled on claudex-loop, with a fresh Claude reviewer (owner choice, 2026-12-02: Claude only,
no second provider). **Medium:** pass `size: medium`; 1 round, a 2nd only if a high-severity
finding or a question is open; medium/low findings are recorded and fixed if cheap but do not
block approval. **Big:** the loop below, at most 5 rounds.

Round 1: compute `PLAN_SHA=$(sha256sum <plan> | cut -d' ' -f1)` and dispatch
`strategy-red-team` with **only**: `mode: plan`, the issue list, worktrees, the integration plan
path, `plan_sha256`, base commit. Do not paste the implementer's report or your own opinion
into the prompt (C1): the reviewer reads the plan as a newcomer, so anything not written in the
plan does not count. Keep the reviewer's agent id: **the same reviewer is resumed every round**
(SendMessage to that id). Start a fresh one only if it is gone; then pass the previous verdicts.

Record each round, append-only, under `## Red Team verdict — round N (plan)` in the plan: the
verdict line, `PLAN_SHA256`, and each finding as one line (id, severity, summary) — not the
verdict verbatim. The dispositions answer them line by line.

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

- `APPROVE` with no open question, no open high/medium finding (Medium size: no open high
  finding), every checklist item evidenced,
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

Evidence is the targeted tests plus, only when the change touches shared `src/` code or risk is
not low, `$PY scripts/compare_failures.py --run` (full suite ~30 min on Windows; CI ~6 min). Its
one line must read `OK: …`; never re-run the suite on a base copy to compare. `NO BASELINE` →
run `--run --update` once in a clean `origin/main` worktree and commit
`docs/automation/known-failures/<env>.txt` with the session-end bookkeeping commit.

Per issue (Small: in batch order; Medium/Big: in the plan's order): dispatch `issue-implementer`, mode `implement`, with
that issue's worktree and its brief: Small — investigation findings and quoted owner answers;
Medium/Big — its section of the plan (include the plan file in the first issue's commit).
`PLAN_INVALID` → back to step 6 with the updated plan. `SIZE_EXCEEDED` (a Small fix outgrew
Small) → stop and ask the owner which level to use. Otherwise check its evidence yourself: rerun the targeted tests it
names, `git -C <wt> diff origin/main...HEAD --stat`, `git ls-files --eol` on changed files.
Small and Medium: also read the whole diff (`git -C <wt> diff origin/main...HEAD`) — it replaces
step 8 — and record `HEAD_SHA=$(git -C <wt> rev-parse HEAD)` once you have read it.

## 8. Red Team implementation review (Big only)

Record `HEAD_SHA=$(git -C <wt> rev-parse HEAD)`. Dispatch `strategy-red-team`,
`mode: implementation`, with issue, worktree, plan path, `head_sha`. Same loop as step 6 (same
reviewer resumed each round, findings with ids and severity, a disposition per finding, no
high/medium finding or question left open); the approval is bound to `head_sha`, so any new
commit means a new round. At most 5 rounds, then ask the owner. Record it as in step 6 (verdict
line, `REVIEWED_SHA`, one line per finding) in `AUTOMATION_LOG.md` and, with the bookkeeping
commit, in the plan file under `## Red Team verdict — round N (implementation)` — never as a
commit on the change itself (that would move the head). Non-approval → back to step 7.

## 9. Push gate (all must hold; otherwise do not push and record why)

- Issue resolved with evidence; acceptance criteria met.
- Targeted tests green locally; `compare_failures` printed `OK` when it was required (step 7).
- Big: final Red Team `APPROVE` with `REVIEWED_SHA == HEAD_SHA`. Medium: plan approved (step 6)
  and you read the whole diff. Small: you read the whole diff.
- No unanswered owner question on this issue.
- Nothing in it needs an owner-only action.
- The last commit's body contains `Closes #<n>` (GitHub closes the issue on push to `main`).

Immediately before pushing (C4):

```
git -C <wt> remote get-url origin          # must end with Find-Your-Job-With-AI-Public (.git optional)
git -C <wt> rev-parse HEAD                  # must equal the SHA you checked (Big: REVIEWED_SHA)
git -C <wt> fetch origin
git -C <wt> merge-base --is-ancestor origin/main HEAD   # main has not moved
git -C <wt> push origin HEAD:main           # never --force
```

If `origin/main` moved: `git -C <wt> rebase origin/main` (only these unpushed commits), rerun
the targeted tests. A conflict or a changed diff means a new review on the new SHA (Big: step 8;
otherwise your diff read); a clean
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
2. Note for the session-end commit: registry row `Done`, commit sha, date; plan status line
   `Done <sha>`; one log entry. No registry refresh or bookkeeping commit per push.
3. Remove the issue worktree if clean: `git worktree remove $WT_ROOT/fyj-<n>`.
4. Next issue of the batch (step 7); when the batch is done, step 2.

## 12. Leftover branches or PRs

Any open PR or extra remote branch is old work: re-read its issue on current `origin/main`
(still valid? fixed elsewhere? superseded?). If still wanted, bring it onto `main` through
steps 5–10 at its size (Big: combined Red Team review; push gate). Otherwise report it to the owner; do not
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
