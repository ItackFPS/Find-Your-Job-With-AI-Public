# Issue automation — design

Status: approved by the owner 2026-12-01 with five conditions (C1–C5), folded in below.

## Intent

Turn GitHub issue resolution on `ItackFPS/Find-Your-Job-With-AI-Public` into a repeatable,
largely autonomous workflow: triage → investigate → plan → independent Red Team review →
implement → verify → PR → CI → final Red Team review → merge. The owner is the decision-maker
only when a decision is genuinely theirs; every such question is recorded with a recommended
answer in an editable file.

## Goals

- Reusable: one command (`/issue-run`) restarts the loop in any session.
- Independent criticism: plans and finished diffs are judged by a separate agent that
  re-investigates from the repository, not from the implementer's narrative.
- Persistent state in the repo: issue registry, decision registry, approved plans, log.
- Never silently drop an issue; every open issue has a status.
- Merge automatically only when every gate in "Merge gate" holds.

## Non-goals

- No GitHub Actions bot running Claude: it needs a paid cloud key, which CLAUDE.md §8 forbids
  without explicit approval. The loop runs only while a Claude Code session runs it.
- No change to CI, the `Protect main` ruleset, or repo settings.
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
- `Protect main` ruleset: PR required (0 approvals), required checks `test`, `frontend`,
  `gitleaks`; no force-push, no deletion. `allow_auto_merge=false` → merge by hand, squash.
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
3. Local-only state in `FYJ-workspace/`. No PR churn, but unversioned and machine-bound.
   Rejected by owner.

## Components

| Component | Form | Location |
|---|---|---|
| Issue Manager | skill `issue-run` (orchestrator procedure) | `.agents/skills/issue-run/SKILL.md` (+ symlink in `.claude/skills/`) |
| Implementation Agent | subagent `issue-implementer` (full tools, one worktree) | `.claude/agents/issue-implementer.md` |
| Strategy Red Team | subagent `strategy-red-team` (read-only: Read, Grep, Glob, Bash for read-only git/gh/pytest) | `.claude/agents/strategy-red-team.md` |
| Issue registry | Markdown table, one row per open/recent issue | `docs/automation/ISSUE_REGISTRY.md` |
| Decision registry | one section per question, owner-editable | `docs/automation/ISSUE_DECISIONS.md` |
| Plans | approved plan per issue, Red Team verdicts appended | `docs/automation/plans/issue-<n>-plan.md` |
| Log | append-only dated entries | `docs/automation/AUTOMATION_LOG.md` |
| Usage doc | how to run/maintain | `docs/automation/README.md` |

`.gitignore` changes `.claude/` → `.claude/*` + `!.claude/agents/` so only the agent
definitions are tracked.

## Red Team independence

- It receives only: issue number, plan path (or PR number/diff range), worktree path. Never the
  implementer's chat or reasoning.
- It has its own investigation checklist (C1), run before it reads the plan's conclusions:
  re-read the issue and comments, locate the code path itself, reproduce where cheap, then
  answer the 14 questions of the brief. Every answer cites evidence from the actual code or a
  command it ran (`file:line`, output); "the plan says" is not evidence.
- It is never told to produce rejections or meet a quota; approval is expected when the
  evidence supports it.
- Verdict: `APPROVE` / `REQUEST_CHANGES` / `REJECT` / `ALTERNATIVE`, plus a mandatory
  "what I tried to break" section. An APPROVE without evidence is invalid and treated as
  REQUEST_CHANGES by the orchestrator.
- Read-only tools; it cannot edit the plan or code it judges.
- Two modes: `plan` (before implementation) and `implementation` (diff `origin/main...HEAD`
  + test evidence + CI). Revision loop is capped at 3 rounds; the 4th outcome is `Blocked`
  with the disagreement written to the plan and the decision registry.

## Lifecycle per issue

Statuses (registry column): Pending investigation, Investigating, Awaiting user decision,
Plan preparation, Red Team review, Approved for implementation, Implementing, Testing,
Awaiting CI, Ready to merge, Merged, Blocked, Rejected / Won't fix.

1. **Triage** (orchestrator): read issue + comments + linked PRs; classify; check duplicates
   and "already fixed" against `origin/main`; set priority (title `[P0]`–`[P3]` prefix, then the
   brief's ordering: security > critical bug > high-impact bug > regression > bug > perf >
   feature > docs).
2. **Decision check**: if the issue needs an owner decision not already in
   `ISSUE_DECISIONS.md`, write the question with a recommended answer, set `Awaiting user
   decision`, move to the next issue.
3. **Investigate + plan** (implementer, in `fyj-<n>` worktree): reproduce, root cause, plan
   (template in the skill). Trivial changes get a short plan, still reviewed.
4. **Plan review** (Red Team) → revise loop.
5. **Implement + verify** (implementer): branch `<type>/<n>-<slug>`, regression test first for
   bugs, targeted tests, then `pytest -m "not network"` when risk warrants, frontend checks if
   `frontend/` changed. Commits per CLAUDE.md §11.6.
6. **Draft PR** with the template + Red Team plan verdict; wait for CI.
7. **Implementation review** (Red Team) on the PR diff and CI result.
8. **Merge gate** → squash merge → verify merge commit on `main` and issue closed → registry,
   plan archived (status line), log.
9. Refresh issue list; next issue.

An issue's approved plan travels in that issue's PR, so it merges with the fix. The registry,
decision registry and log are edited only by the orchestrator, in one
`chore(automation): update issue registry` PR per session (kept open during the session and
merged at its end through the same gate), so issue PRs never conflict on shared files.

## Merge gate (all must hold)

Issue resolved with evidence; acceptance criteria met; targeted + relevant suite green locally;
required checks `test`, `frontend`, `gitleaks` green and no other failing check;
`python-audit` green; final Red Team `APPROVE`; no open owner decision on the issue; PR
`MERGEABLE`/`CLEAN`; PR does not need owner-only actions (live credentials, releases,
signing, real data). Otherwise the PR stays open and the registry says what blocks it.
Squash merge via `gh pr merge --squash --repo … --match-head-commit <sha>`; never `--admin`.

Immediately before merging (C4): verify the PR's base repository is
`ItackFPS/Find-Your-Job-With-AI-Public`, its base branch is `main`, and its head commit equals
the SHA recorded in the final Red Team verdict. If the head moved, the final review is repeated
on the new SHA. `--match-head-commit` makes GitHub refuse the merge if the head changes between
the check and the merge.

## Owner-only items

Issues needing real data, personal credentials, a clean VM, release publication, code-signing
purchase, or labelling are marked `Blocked (owner action)` with the exact step needed; they
are never "worked around".

## Existing open PRs (#327–#332)

Each is reviewed independently (C2); existing does not mean ready. Per PR: re-check that its
issue is still valid on current `origin/main` (not fixed elsewhere, not superseded, owner
answers still current), then a full Red Team implementation review including regression risk,
then the merge gate. A PR that fails goes back to the implementer or stays open with the reason.

## Registry completeness (C3)

Every open issue on GitHub appears in `ISSUE_REGISTRY.md` — including awaiting-decision,
blocked, owner-only and duplicate issues. Each `/issue-run` session starts and ends with a
refresh against `gh issue list --state open` (new issues added as `Pending investigation`,
issues closed on GitHub moved to the closed section with how they closed), and refreshes again
after every merge.

## Decision registry rule (C5)

Each question has two separate fields: **Recommended answer** (written by the agent) and
**Owner answer** (written only by the owner, or by the agent quoting the owner's words from
chat with date). Status is `Awaiting confirmation` until the Owner answer is filled. The
agent never copies a recommendation into the Owner answer and never acts on a recommendation
as if confirmed; issues depending on it stay `Awaiting user decision`. Owner decisions
recorded earlier (memory/PR history) are imported only with their source quoted.

## Validation of the system

First run on one suitable issue must exercise: a real plan, at least one Red Team
`REQUEST_CHANGES`/`REJECT` (if the first plan is approved honestly, the validation records that
instead of faking a rejection), revision, implementation, tests, PR, CI, final review.

## Left to the builder

Exact wording of agent prompts, plan template, registry column formatting, and which issue is
used for validation (pick a small, offline, well-specified bug).
