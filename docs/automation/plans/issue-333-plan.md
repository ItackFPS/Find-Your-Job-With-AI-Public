# Issue #333 — Issue automation system: implementation plan

> For agentic workers: executed natively by the session that wrote it (owner asked for minimal
> intervention; design already owner-approved). Steps use checkboxes.

**Goal:** Ship the `/issue-run` workflow (Issue Manager skill, implementer and Strategy Red Team
subagents, registries, log, usage doc) and validate it on one real issue.

**Architecture:** Markdown-only tooling. The orchestrating session follows
`.agents/skills/issue-run/SKILL.md`; it dispatches `issue-implementer` (writes in one worktree)
and `strategy-red-team` (read-only) by name via the Agent tool. State lives in
`docs/automation/`.

**Tech stack:** Claude Code skills/subagents, `gh`, `git`, existing pytest/npm checks.

**Spec:** `docs/automation/DESIGN.md`

## Global constraints

- Repo `ItackFPS/Find-Your-Job-With-AI-Public`; every `gh` call passes `--repo`.
- Never work in the owner's main checkout; worktrees under `FYJ-workspace/public-repo-worktrees/`.
- Merge: `gh pr merge <n> --squash --match-head-commit <sha> --repo …`; never `--admin`.
- Files LF (check `git ls-files --eol`).
- No change to `src/`, `frontend/`, CI or ruleset.

## Review focus

1. Red Team handed the implementer's reasoning → independence lost. Agent file states inputs it
   accepts; skill dispatch template passes only issue/plan path/SHA/worktree.
2. PR head changes after final review → stale approval merged. Skill merge step re-reads
   `headRefOid` and uses `--match-head-commit`.
3. A recommendation written into "Owner answer" → fake decision. Decision template + skill rule.
4. An open issue missing from the registry (new issue mid-session) → silent abandonment. Skill
   refresh step diffs `gh issue list` against registry numbers.
5. Subagent writes into the wrong checkout (cwd resets to main checkout) → private history
   polluted. Implementer agent must `cd` to the given absolute worktree path and verify
   `git remote get-url origin` + branch before any edit.

---

### Task 1: Agents and gitignore exception

**Files:** Create `.claude/agents/strategy-red-team.md`, `.claude/agents/issue-implementer.md`;
modify `.gitignore` (`.claude/` → `.claude/*` + `!.claude/agents/`).

- [ ] Write both agent files (frontmatter: name, description, tools, model inherit).
      Red Team tools: Read, Grep, Glob, Bash (read-only use). Verdict block format:
      `VERDICT: APPROVE|REQUEST_CHANGES|REJECT|ALTERNATIVE`, `REVIEWED_SHA: <sha or n/a>`.
- [ ] Verify: `git check-ignore -v .claude/agents/strategy-red-team.md` prints nothing (exit 1);
      `git check-ignore .claude/settings.local.json` still ignored.

### Task 2: Issue Manager skill

**Files:** Create `.agents/skills/issue-run/SKILL.md`.

- [ ] Procedure: preflight (repo identity, worktree), registry refresh, select issue, decision
      check, dispatch implementer (plan), dispatch Red Team (plan), loop ≤3, implement, PR,
      CI, Red Team (implementation), pre-merge checks C4, merge, post-merge verification,
      registry/log, next issue. Existing-PR path (C2).
- [ ] Verify: symlink `.claude/skills/issue-run` in the operator checkout resolves (local only,
      not committed); skill file frontmatter parses (name/description present).

### Task 3: Registries, log, usage doc

**Files:** Create `docs/automation/README.md`, `ISSUE_REGISTRY.md` (all 52 open issues, C3),
`ISSUE_DECISIONS.md` (template + pending questions with recommendation/owner fields, C5),
`AUTOMATION_LOG.md`; modify `docs/README.md` (list `automation/` and its exception).

- [ ] Generate registry rows from `gh issue list --state open --json` (no hand-typed numbers).
- [ ] Verify: count of issue rows == `gh issue list --state open --limit 200 --json number | jq length`.

### Task 4: Commit, push, draft PR

- [ ] Commit per task (docs scope `automation`), push, draft PR `Closes #333`.
- [ ] CI green (`test`, `frontend`, `gitleaks`).

### Task 5: Lifecycle validation

- [ ] Run the skill on one small offline bug; record plan, verdict(s), revision, tests, PR in
      registry/log. Then Red Team implementation review of #333 itself before merge.
