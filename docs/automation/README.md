# Issue automation

A repeatable, Claude Code–driven workflow that takes open GitHub issues of this repository from
triage to a gated merge, with an independent Strategy Red Team reviewing every plan and every
finished pull request. Design and the owner's conditions C1–C5: [`DESIGN.md`](DESIGN.md).

It does **not** run in the background. It runs while a Claude Code session runs `/issue-run`.
(A GitHub Actions bot would need paid cloud inference, which `CLAUDE.md` §8 rules out.)

## Pieces

| File | Role |
|---|---|
| `.claude/skills/issue-run/SKILL.md` | Issue Manager: the orchestrator's procedure (`/issue-run`) |
| `.claude/agents/issue-implementer.md` | Implementation agent: reproduce, root-cause, plan, implement, test — in one worktree |
| `.claude/agents/strategy-red-team.md` | Strategy Red Team: independent, read-only review of plans and PRs |
| [`ISSUE_REGISTRY.md`](ISSUE_REGISTRY.md) | Status of every open issue (C3) |
| [`ISSUE_DECISIONS.md`](ISSUE_DECISIONS.md) | Owner questions: recommendation vs owner answer, kept separate (C5) |
| [`plans/`](plans/) | `issue-<n>-plan.md`: plan + plan-review verdicts, merged with the fix |
| [`AUTOMATION_LOG.md`](AUTOMATION_LOG.md) | Append-only log of actions, failures, merges |

`.claude/` is gitignored except these agents and this one skill (see `.gitignore`).

## Running it

1. Use a checkout of the **public** repository's `main`, never a checkout whose `main` is the
   private history. The operator checkout is
   `FYJ-workspace/public-repo-worktrees/fyj-ops` (create once:
   `git worktree add <path>/fyj-ops origin/main` from any public-repo clone).
2. Open Claude Code in that folder and type `/issue-run` (optionally `/issue-run #<n>` for one
   issue, or `/issue-run status` for a report only).
3. Answer questions by editing "Owner answer" in `ISSUE_DECISIONS.md` (or in chat). The next run
   picks the answers up.

Optional recurring runs: a local scheduled Claude Code task (desktop app) that runs
`/issue-run` in the operator checkout. It runs only while the machine and app are on.

## Lifecycle

Statuses: Pending investigation → Investigating → (Awaiting user decision) → Plan preparation →
Red Team review → Approved for implementation → Implementing → Testing → Awaiting CI →
Ready to merge → Merged. Side exits: Blocked (with reason), Rejected / Won't fix.

1. Refresh the registry against GitHub (every open issue gets a row).
2. Pick the next item: existing open PRs first, then by severity and `[P0]`–`[P3]`.
3. Triage; check for duplicates and fixes already on `main`.
4. Owner decision needed and not confirmed → question with recommendation, skip to next issue.
5. Implementer writes the plan in a fresh worktree `fyj-<n>` from `origin/main`.
6. Red Team reviews the plan independently (its own investigation first; no quota; up to 3
   rounds, then Blocked).
7. Implementer implements test-first; orchestrator re-checks the evidence.
8. Draft PR with the template, `Closes #<n>`; CI.
9. Red Team reviews the PR at a recorded head SHA; verdict posted as a PR comment.
10. Merge gate (below), squash merge, verify, update registry and log, next issue.

## Merge gate

All of: issue resolved with evidence · acceptance criteria met · local tests green · required
checks `test`, `frontend`, `gitleaks` green and no failing check · final Red Team `APPROVE` ·
no open owner question on the issue · PR mergeable and clean · no owner-only action needed.

Immediately before merging (C4): the PR's base is `ItackFPS/Find-Your-Job-With-AI-Public` /
`main` and its head SHA equals the SHA the Red Team approved; the merge uses
`gh pr merge --squash --match-head-commit <sha>`. A moved head means a new final review.
Never `--admin`.

## Maintaining it

- Change the procedure in the skill or agent files through a normal PR; keep `DESIGN.md` in sync.
- The registry, decisions and log are written only by the orchestrator, in one bookkeeping PR
  per session (`chore(automation): update issue registry`), so issue PRs do not conflict.
- If the Red Team approves everything or rejects everything over many issues, review its prompt
  against the evidence in the plans — do not add quotas.
- Owner-only work (real data, personal credentials, clean VM, release, signing, labelling) is
  marked Blocked with the exact step needed; it is never worked around.
