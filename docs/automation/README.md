# Issue automation

A repeatable, Claude Code–driven workflow that takes open GitHub issues of this repository from
triage to a gated push on `main` (no branches, no pull requests), with an independent Strategy
Red Team reviewing every plan and every finished change. Design and the owner's conditions C1–C5: [`DESIGN.md`](DESIGN.md).

It does **not** run in the background. It runs while a Claude Code session runs `/issue-run`.
(A GitHub Actions bot would need paid cloud inference, which `CLAUDE.md` §8 rules out.)

## Pieces

| File | Role |
|---|---|
| `.claude/skills/issue-run/SKILL.md` | Issue Manager: the orchestrator's procedure (`/issue-run`) |
| `.claude/agents/issue-implementer.md` | Implementation agent: reproduce, root-cause, plan, implement, test — in one worktree |
| `.claude/agents/strategy-red-team.md` | Strategy Red Team: fresh-eyes, read-only review of plans and changes — asks until it understands, then challenges and completes |
| [`ISSUE_REGISTRY.md`](ISSUE_REGISTRY.md) | Status of every open issue (C3) |
| [`ISSUE_DECISIONS.md`](ISSUE_DECISIONS.md) | Past confirmed owner answers (history only; new questions are asked in chat) |
| [`plans/`](plans/) | `issue-<n>-plan.md`: one plan per issue (`integration-<date>.md` when several are grouped on request) + review verdicts, committed with the fix |
| [`AUTOMATION_LOG.md`](AUTOMATION_LOG.md) | Append-only log of actions, failures, pushes |

`.claude/` is gitignored except these agents and this one skill (see `.gitignore`).

## Running it

1. Use a checkout of the **public** repository's `main`, never a checkout whose `main` is the
   private history. The operator checkout is
   `FYJ-workspace/public-repo-worktrees/fyj-ops` (create once:
   `git worktree add --detach <path>/fyj-ops origin/main` from any public-repo clone).
2. Open Claude Code in that folder and type `/issue-run` (optionally `/issue-run #<n>` for one
   issue, or `/issue-run status` for a report only).
3. The orchestrator asks owner questions directly in chat (with a recommended answer) and
   records your answer in the log and in the commit it shapes.

Optional recurring runs: a local scheduled Claude Code task (desktop app) that runs
`/issue-run` in the operator checkout. It runs only while the machine and app are on.

## Lifecycle

Statuses: Pending investigation → Investigating → (Awaiting user decision) → Plan preparation →
Red Team review → Approved for implementation → Implementing → Testing → Ready to push →
Done (pushed to `main`, CI green). Side exits: Blocked (with reason), Rejected / Won't fix.

1. Refresh the registry against GitHub (every open issue gets a row).
2. Pick the next issue by severity and `[P0]`–`[P3]` — Small issues as one batch
   (one question round), Medium and Big one at a time; review scales with size (2026-12-04).
3. Investigate each one (detached worktree `fyj-<n>` from `origin/main`): triage, reproduce,
   root cause, and the owner questions it depends on. No plan yet.
4. Ask the owner **all** the questions together in chat (and any follow-ups) before planning.
5. Implementer writes **one plan** for the issue, once every question is answered.
6. Red Team reviews that plan with fresh eyes, as a newcomer: understands the problem and the
   plan, asks every question it has, challenges it to find bugs, adds what is missing. The plan
   is revised (or the owner asked) until it has no open question; no quota. Same reviewer every
   round, findings with ids and severity, an accept/reject reply per finding, approval tied to
   the plan's hash; after 5 rounds the owner decides (claudex-loop style, Claude reviewer).
7. Implementer implements each issue test-first, one at a time; orchestrator re-checks the evidence.
8. Red Team reviews the local commits at a recorded head SHA; verdict saved in the log.
9. Push gate (below), `git push origin HEAD:main` with `Closes #<n>` in the commit.
10. CI on `main` (fix forward or revert on failure), update registry and log, next issue.

## Push gate

All of: issue resolved with evidence · acceptance criteria met · local tests green · final Red
Team `APPROVE` · no open owner question on the issue · no owner-only action needed.

Immediately before pushing (C4): `origin` is `ItackFPS/Find-Your-Job-With-AI-Public`, `HEAD`
equals the SHA the Red Team approved, and `origin/main` is an ancestor of `HEAD`; then
`git push origin HEAD:main` (never `--force`). If `main` moved, rebase, re-test, and re-review
if the diff changed. CI (`test`, `frontend`, `gitleaks`) runs on the pushed commit; a red
`main` is fixed forward or reverted at once.

## Maintaining it

- Change the procedure in the skill or agent files with a normal commit on `main`; keep `DESIGN.md` in sync.
- The registry, decisions and log are written only by the orchestrator, in one bookkeeping
  commit per session (`chore(automation): update issue registry`), so issue commits do not conflict.
- If the Red Team approves everything or rejects everything over many issues, review its prompt
  against the evidence in the plans — do not add quotas.
- Owner-only work (real data, personal credentials, clean VM, release, signing, labelling) is
  marked Blocked with the exact step needed; it is never worked around.
