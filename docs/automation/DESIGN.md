# Issue automation — design

Status: approved by the owner 2026-12-01 with five conditions (C1–C5), folded in below.
Amended 2026-12-02: the owner moved the project to direct work on `main` (no branches, no PRs).

## Intent

Turn GitHub issue resolution on `ItackFPS/Find-Your-Job-With-AI-Public` into a repeatable,
largely autonomous workflow: triage → investigate → plan → independent Red Team review →
implement → verify → final Red Team review → push to `main` → CI. The owner is the decision-maker
only when a decision is genuinely theirs; every such question is recorded with a recommended
answer in an editable file.

## Goals

- Reusable: one command (`/issue-run`) restarts the loop in any session.
- Independent criticism: plans and finished diffs are judged by a separate agent that
  re-investigates from the repository, not from the implementer's narrative.
- Persistent state in the repo: issue registry, approved plans, log (owner answers quoted there).
- Never silently drop an issue; every open issue has a status.
- Push to `main` automatically only when every gate in "Push gate" holds.

## Non-goals

- No GitHub Actions bot running Claude: it needs a paid cloud key, which CLAUDE.md §8 forbids
  without explicit approval. The loop runs only while a Claude Code session runs it.
- No change to CI or repo settings.
- No new runtime dependency; nothing under `src/` or `frontend/` changes for this system.

## Anti-goals (failure even if it "works")

- Red Team rubber-stamping — prevented by its own evidence checklist and the required "what I
  tried to break" section, never by a rejection quota (C1). Honest approval is a valid outcome.
- Issues closed by a superficial patch, a disabled test, or a weakened assertion.
- Product or architecture decisions taken on the owner's behalf.
- Touching the private repository or the private-history `main` of the owner's main checkout.

## Constraints found in the repository

- The owner's main checkout (`Find-Your-Job-With-AI/`) has a local `main` that is the **private**
  repo's history (no merge base with `origin/main`) plus personal config edits. The system never
  works there. All work happens in worktrees from `origin/main` under
  `FYJ-workspace/public-repo-worktrees/` (`fyj-<issue>` per issue).
- `gh` must always get `--repo ItackFPS/Find-Your-Job-With-AI-Public` (PR numbers overlap with
  the private repo).
- No ruleset on `main` (owner's choice, 2026-12-02): work is pushed directly, so the push gate
  below is the only guard. CI (`test`, `frontend`, `gitleaks`) runs on every push to `main`.
- `.claude/` is gitignored; Claude Code loads subagents only from `.claude/agents/`. Skills are
  tracked in `.agents/skills/` and symlinked into `.claude/skills/` (see `skills-lock.json`).
- `docs/README.md` says dated plans are not kept in the tree. The owner explicitly asked for
  `docs/automation/plans/`; this directory is the documented exception.
- Owner preference: work issues sequentially, no parallel agent swarm.

## Approaches considered

1. **Skill + two subagents + Markdown registries in the repo (chosen by owner, option 1).**
   The orchestrator (the session running `/issue-run`) is the Issue Manager; implementation
   and Red Team are subagents with separate contexts. State is versioned and editable.
   Cost: bookkeeping commits, decisions are public.
2. GitHub-native state (status labels + decision comments). No files, but no single readable
   registry and harder to keep plan history. Rejected by owner.
3. Local-only state in `FYJ-workspace/`. No commit churn, but unversioned and machine-bound.
   Rejected by owner.

## Components

| Component | Form | Location |
|---|---|---|
| Issue Manager | skill `issue-run` (orchestrator procedure) | `.agents/skills/issue-run/SKILL.md` (+ symlink in `.claude/skills/`) |
| Implementation Agent | subagent `issue-implementer` (full tools, one worktree) | `.claude/agents/issue-implementer.md` |
| Strategy Red Team | subagent `strategy-red-team` (read-only: Read, Grep, Glob, Bash for read-only git/gh/pytest) | `.claude/agents/strategy-red-team.md` |
| Issue registry | Markdown table, one row per open/recent issue | `docs/automation/ISSUE_REGISTRY.md` |
| Decision history | owner answers confirmed before 2026-12-02 (read-only) | `docs/automation/ISSUE_DECISIONS.md` |
| Plans | one integration plan per batch, Red Team verdicts appended | `docs/automation/plans/integration-<date>.md` |
| Log | append-only dated entries | `docs/automation/AUTOMATION_LOG.md` |
| Usage doc | how to run/maintain | `docs/automation/README.md` |

`.gitignore` changes `.claude/` → `.claude/*` + `!.claude/agents/` so only the agent
definitions are tracked.

## Red Team independence

- It receives only: issue number, plan path (or head SHA/diff range), worktree path. Never the
  implementer's chat or reasoning.
- Fresh-eyes stance (amended 2026-12-02 at the owner's request): it reads the plan as a
  newcomer who knows nothing. Step 1, understand: restate the problem and the plan in plain
  words and list every question (unclear terms, unstated assumptions, missing why, unmentioned
  cases), answering what it can from the code with evidence and marking the rest open (for the
  plan author or the owner). Step 2, challenge: concrete failure scenarios, reproduced where
  cheap. Step 3, complete: ready-to-paste missing steps, tests, edge cases. Every answer cites
  `file:line` or a command and its output; "the plan says" is not evidence.
- It cannot approve while any of its questions is open. Open questions go to the implementer
  (answered in the plan) or the owner (asked in chat), and the review repeats until none
  remain.
- Loop mechanics modelled on claudex-loop (owner choice 2026-12-02, Claude reviewer only):
  the same reviewer is resumed every round; each finding has a stable id, kind, severity
  (high/medium/low), location, evidence and fix; the author answers each one (accepted + where,
  or rejected + evidence) in a dispositions section; resolved items are not relitigated without
  new evidence; approval needs no open question or high/medium finding and is bound to the
  plan's SHA-256 (or the change's head SHA), so any edit means a new round; at most 5 rounds,
  then the owner sees the unresolved findings. Verdicts are appended to the plan as the log.
- It is never told to produce rejections or meet a quota; approval is expected when the
  evidence supports it.
- Verdict: `APPROVE` / `REQUEST_CHANGES` / `REJECT` / `ALTERNATIVE`, plus a mandatory
  "what I tried to break" section. An APPROVE without evidence is invalid and treated as
  REQUEST_CHANGES by the orchestrator.
- Read-only tools; it cannot edit the plan or code it judges.
- Two modes: `plan` (before implementation) and `implementation` (diff `origin/main...HEAD`
  + test evidence + CI). After 5 rounds without approval the issue is `Blocked`
  with the disagreement written to the plan and asked to the owner in chat.

## Lifecycle per issue

Statuses (registry column): Pending investigation, Investigating, Awaiting user decision,
Plan preparation, Red Team review, Approved for implementation, Implementing, Testing,
Ready to push, Done, Blocked, Rejected / Won't fix.

1. **Triage** (orchestrator): read issue + comments; classify; check duplicates
   and "already fixed" against `origin/main`; set priority (title `[P0]`–`[P3]` prefix, then the
   brief's ordering: security > critical bug > high-impact bug > regression > bug > perf >
   feature > docs).
2. **Small issues batched, Medium/Big one at a time**, review scaled by size (owner, 2026-12-04;
   `docs/superpowers/specs/2026-12-04-issue-run-faster-design.md`, in git history).
   **Investigate** it (implementer, in a detached `fyj-<n>`
   worktree from `origin/main`): reproduce, root cause, owner questions. No plan yet.
3. **Ask everything once** (amended 2026-12-02 at the owner's request): all owner questions of
   the batch, with recommendations, in chat together, follow-ups included. No answer →
   `Awaiting user decision`, the issue leaves the batch.
4. **One integration plan** for the batch once every question is answered, then **one plan
   review** (Red Team) → revise loop.
5. **Implement + verify** (implementer): local commits (no branch), regression test first for
   bugs, targeted tests, then `pytest -m "not network"` when risk warrants, frontend checks if
   `frontend/` changed. Commits per CLAUDE.md §11.5, `Closes #<n>` in the last one.
6. **Implementation review** (Red Team) on `origin/main...HEAD` at a recorded SHA.
7. **Push gate** → `git push origin HEAD:main` → CI on `main` (fix forward or revert if red)
   → verify issue closed → registry, plan archived (status line), log.
8. Refresh issue list; next issue.

The batch's integration plan is committed with the first fix of the batch. The registry and log
are edited only by the orchestrator, in one `chore(automation): update issue registry` commit
per session pushed to `main`, so issue commits never conflict on shared files.

## Push gate (all must hold)

Issue resolved with evidence; acceptance criteria met; targeted + relevant suite green locally;
final Red Team `APPROVE`; no open owner decision on the issue; the change needs no owner-only
action (live credentials, releases, signing, real data). Otherwise nothing is pushed and the
registry says what blocks it.

Immediately before pushing (C4): verify `origin` is `ItackFPS/Find-Your-Job-With-AI-Public`,
`HEAD` equals the SHA recorded in the final Red Team verdict, and `origin/main` is an ancestor
of `HEAD`. Push with `git push origin HEAD:main`, never `--force` (a non-fast-forward push is
refused, which plays the role `--match-head-commit` played for PRs). If `main` moved, rebase,
re-test, and repeat the final review when the diff changed. After the push, CI must go green
on `main` (`test`, `frontend`, `gitleaks`, `python-audit`); a red `main` is fixed forward or
reverted immediately.

## Owner-only items

Issues needing real data, personal credentials, a clean VM, release publication, code-signing
purchase, or labelling are marked `Blocked (owner action)` with the exact step needed; they
are never "worked around".

## Leftover branches or PRs

The open PRs that existed when this system was designed were merged or closed on 2026-12-02.
Any branch or PR that appears later is re-checked against current `origin/main` and, if still
wanted, brought onto `main` through the same review and push gate; never merged blindly.

## Registry completeness (C3)

Every open issue on GitHub appears in `ISSUE_REGISTRY.md` — including awaiting-decision,
blocked, owner-only and duplicate issues. Each `/issue-run` session starts and ends with a
refresh against `gh issue list --state open` (new issues added as `Pending investigation`,
issues closed on GitHub moved to the closed section with how they closed), via
`scripts/registry_refresh.py`.

## Owner decisions (C5)

Amended 2026-12-02 at the owner's request: questions are asked directly in chat (recommended
option first, alternatives with trade-offs), not written into `ISSUE_DECISIONS.md`, which now
only keeps the answers confirmed before that date. The owner's answer is recorded, quoted with
the date, in `AUTOMATION_LOG.md` and in the body of the commit it shapes. The agent never acts
on its own recommendation as if confirmed; an unanswered question leaves the issue `Awaiting
user decision`.

## Validation of the system

First run on one suitable issue must exercise: a real plan, at least one Red Team
`REQUEST_CHANGES`/`REJECT` (if the first plan is approved honestly, the validation records that
instead of faking a rejection), revision, implementation, tests, final review, push, CI.

## Left to the builder

Exact wording of agent prompts, plan template, registry column formatting, and which issue is
used for validation (pick a small, offline, well-specified bug).
