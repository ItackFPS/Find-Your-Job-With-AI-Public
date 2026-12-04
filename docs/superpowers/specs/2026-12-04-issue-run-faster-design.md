# `/issue-run`: faster, more autonomous, fewer tokens — design

Status: draft, awaiting owner approval (2026-12-04).

## Why

38 issues are open; even the 6 bugs (#277, #279, #287, #288, #337, #338, all P3) take a long,
token-heavy `/issue-run` each. Measured sinks (AUTOMATION_LOG, 2026-12-02/03 runs):

- one issue per full cycle, each subagent starting cold (~250k tokens for one implementer);
- the full suite (~30 min) run twice — at HEAD and at a base copy — only to prove the same 46
  environment failures (model download blocked, etc.) were already there;
- Red Team loops up to 5 rounds for plan and implementation, verdicts copied verbatim (100+ lines);
- registry rebuilt by hand and committed after every push.

## Goals

- Review effort scales with task size.
- Small bugs handled as one batch: one investigation pass, one question round, then fixed and
  pushed one after another without further questions.
- No base-copy full-suite run; test evidence is a one-line comparison against known failures.
- Registry refresh is one script call.

## Non-goals

- Unattended / scheduled runs (option 3; revisit after a few good runs of this version).
- Changing the push gate's safety checks (remote URL, REVIEWED_SHA, no force push, CI on `main`).
- Changing what counts as owner-only.

## Anti-goals

- Weaker evidence: a fix must still show its targeted tests passing and no *new* failure.
- A size label used to dodge review: when work grows past its size, stop and ask (as today).

## Approaches considered

1. Edit the skill only — cheapest change, but mechanical steps still cost tokens every time.
2. **Skill edits + two small scripts — chosen by the owner (2026-12-04).** Small upfront cost,
   saves tokens on every issue.
3. Option 2 run as a nightly cloud routine — most autonomous, but pushes to `main` unwatched
   on an untested process. Deferred.

## Decided

**Review levels by size** (owner, 2026-12-04: scale review by size; medium = "Plan only").

| Size | Definition | Plan review | Implementation review |
|---|---|---|---|
| Small | CLAUDE.md §11.3 "Small", or one package, no contract change, < ~100 changed non-test lines | none | none — orchestrator reads the whole diff, reruns targeted tests |
| Medium | 1–2 packages, no contract change, ~100–300 lines | Red Team, 1 round, max 2; blocks only on high severity | none — orchestrator diff read + CI |
| Big | any §11.4 trigger: contract change, several pipeline stages, > ~300 lines | full loop, max 5 rounds (today) | full loop (today) |

The orchestrator states each issue's size in the question round; the owner can change it.
Mid-way growth past the size → stop and ask (existing rule).

**Batching small bugs** (proposed, owner did not object 2026-12-04): eligible small issues are
investigated together and all their questions asked in one round; then implemented and pushed
one at a time, each through its own push gate and CI check. Medium and big issues stay one at a
time. This replaces the 2026-12-02 "one bug at a time" rule for small tasks only.

**Shorter records:** the log keeps findings + one disposition line each, not verbatim verdicts.
Registry committed once at session end (step 13), not after every push.

**Script `scripts/automation/compare_failures.py`:** runs (or reads) a pytest result, extracts
failed test ids, compares with a known-failures list, prints one line — `OK: no new failures
(N known)` or `NEW FAILURES: <ids>` — exit code 0/1. A `--update` flag rewrites the list
(owner-visible change, committed). Replaces the base-copy run in the implementer and red-team
instructions.

**Script `scripts/automation/registry_refresh.py`:** reads `gh issue list --repo <public>`,
updates `docs/automation/ISSUE_REGISTRY.md` (new → `Pending investigation`, closed → "Recently
closed"), keeps existing status/notes, and checks row count == open issue count.

## Left to the builder

- Known-failures file layout: one list per environment (cloud Linux vs local Windows differ —
  e.g. local CRLF hash tests) — e.g. `docs/automation/known-failures/<env>.txt` with a `--env`
  flag; pick the detection.
- pytest output to parse (junit XML recommended over `-rf` text).
- How registry_refresh preserves hand-written notes; standard library + `gh` only.
- Exact wording of the SKILL.md / agent-file edits; keep them shorter than today, not longer.
- Tests for both scripts (fixture inputs, no network, no real `gh` call).
