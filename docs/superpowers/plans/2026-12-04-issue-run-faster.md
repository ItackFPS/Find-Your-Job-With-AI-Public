# `/issue-run` faster — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `/issue-run` cheaper and faster: size-based review, batched small bugs, a
one-line test-failure comparison, and a scripted issue-registry refresh.

**Architecture:** Two standard-library scripts in `scripts/` (loaded by tests as
`import scripts.<name>`, the existing pattern), plus edits to the skill and its two agent files
so they call the scripts and follow the size levels.

**Tech Stack:** Python 3 standard library (`argparse`, `xml.etree.ElementTree`, `json`,
`subprocess`, `re`), pytest, `gh` CLI.

**Spec:** `docs/superpowers/specs/2026-12-04-issue-run-faster-design.md`

## Global Constraints

- Work only in worktree `D:/Documents/Perso/Moi/Projets/Programmation/Claude/FYJ-workspace/public-repo-worktrees/fyj-issue-run-speed` (detached at `origin/main` f074ce7). Never the owner's checkout `…/Claude/Find-Your-Job-With-AI`.
- Python: `D:/fyjc/Scripts/python.exe` (else `python`); run pytest with the worktree as cwd.
- Standard library + `gh` only; no new dependency.
- Files written with LF (`git ls-files --eol <file>` shows `i/lf` after staging).
- Tests: no network, no real `gh` call, temp paths only, never the personal profile.
- Review levels exactly as the spec table: Small = none; Medium = Red Team plan review, 1 round, max 2, blocks only on high severity, no implementation review; Big = today's full loops (max 5 rounds each).
- Public repo: `ItackFPS/Find-Your-Job-With-AI-Public`; every `gh` call passes `--repo`.
- Deviation from spec (my call): scripts live flat in `scripts/` (`scripts/compare_failures.py`, `scripts/registry_refresh.py`), not `scripts/automation/`, to match how existing tests import scripts.

## Review Focus

1. pytest collection errors (`<error>` in junit) — must count as failures, not be missed.
2. pytest produced no junit file (crash, bad args) — must exit 2 with a clear message, never print `OK`.
3. No known-failures list for this environment — exit 2 telling how to create it, never treat as empty.
4. Known-failures file with comments, blank lines or CRLF — ignored/stripped, ids still match.
5. Registry: an open issue's hand-written Status/Plan/Red Team cells must survive a refresh unchanged; a GitHub title containing `|` must not break the table.

---

### Task 1: `compare_failures.py`

**Files:**
- Create: `scripts/compare_failures.py`
- Create: `docs/automation/known-failures/README.md` (one paragraph: one file per environment, `<env>.txt`, one test id per line, `#` comments allowed, created/updated only with `--update` on a clean `origin/main`)
- Test: `tests/test_compare_failures.py`

**Interfaces:**
- Produces:
  - `parse_junit(path: Path) -> set[str]` — ids `"<classname>::<name>"` of every `<testcase>` holding `<failure>` or `<error>`.
  - `load_known(path: Path) -> set[str]` — stripped non-empty lines not starting with `#`.
  - `compare(failed: set[str], known: set[str]) -> tuple[set[str], set[str]]` — `(new, now_passing)`.
  - `default_env() -> str` — `"windows"` if `sys.platform.startswith("win")` else `"linux"`.
  - `main(argv: list[str] | None = None) -> int` — CLI below.
- CLI: `python scripts/compare_failures.py (--junit PATH | --run) [--env ENV] [--known-dir DIR] [--update] [-- extra pytest args]`
  - `--run`: runs `[sys.executable, "-m", "pytest", "-m", "not network", "-q", "--junitxml=<tmp>", *extra]`, then reads that file.
  - `--known-dir` default `docs/automation/known-failures`; list file `<known-dir>/<env>.txt`.
  - Output, exactly one line on stdout:
    - `OK: no new failures (<K> known, <P> now passing)` → exit 0
    - `NEW FAILURES (<n>): <id>, <id>, …` (sorted) → exit 1
    - `NO BASELINE for <env>: run with --run --update on a clean origin/main` → exit 2
    - `NO RESULT: pytest wrote no junit file` → exit 2
    - with `--update`: writes the sorted failed ids (header `# known failures, <env>, <date>`), prints `UPDATED <env>: <n> known failures` → exit 0

- [ ] **Step 1: Write the failing tests** in `tests/test_compare_failures.py` (build junit XML strings in `tmp_path`):
  - `test_parse_junit_counts_failures_and_errors`: junit with one passing case, one `<failure>`, one `<error>` (collection error, classname `tests.test_x`, name `test_x`) → `{"tests.test_a.TestA::test_f", "tests.test_x::test_x"}`.
  - `test_load_known_ignores_comments_blanks_and_crlf`: file bytes `b"# hdr\r\n\r\ntests.a::t1\r\n  tests.b::t2  \n"` → `{"tests.a::t1", "tests.b::t2"}`.
  - `test_compare_splits_new_and_now_passing`: `compare({"a","b"}, {"b","c"}) == ({"a"}, {"c"})`.
  - `test_main_ok_line_and_exit_0` / `test_main_new_failures_line_and_exit_1`: via `--junit` + `--known-dir tmp_path` + `--env t`; assert exact stdout line (capsys) and return code.
  - `test_main_no_baseline_exit_2`: missing `t.txt` → exit 2, line starts `NO BASELINE for t`.
  - `test_main_no_junit_exit_2`: `--junit` to a missing file → exit 2, `NO RESULT: pytest wrote no junit file`.
  - `test_main_update_writes_sorted_list`: `--update` → file lines after the header are sorted ids; return 0; then a second run without `--update` prints `OK: no new failures (2 known, 0 now passing)`.
  - `test_run_builds_pytest_command`: monkeypatch `subprocess.run` to capture argv and write a junit file to the `--junitxml` path; assert argv contains `"-m", "not network"` and the extra args after `--`.
- [ ] **Step 2: Run** `python -m pytest tests/test_compare_failures.py -q` → FAIL (`ModuleNotFoundError: scripts.compare_failures`).
- [ ] **Step 3: Implement** the interfaces above in `scripts/compare_failures.py`; module docstring states purpose and CLI; write files with `newline="\n"`.
- [ ] **Step 4: Run** `python -m pytest tests/test_compare_failures.py -q` → all pass; `ruff check scripts/compare_failures.py tests/test_compare_failures.py` → clean.
- [ ] **Step 5: Commit** (explicit paths; check `git ls-files --eol`):
  `feat(dev): compare test failures against a known-failures list` — body: replaces the base-copy full-suite run in /issue-run.

### Task 2: `registry_refresh.py`

**Files:**
- Create: `scripts/registry_refresh.py`
- Test: `tests/test_registry_refresh.py`

**Interfaces:**
- Produces:
  - `refresh(text: str, open_issues: list[dict], today: str, repo: str) -> tuple[str, dict]` — pure; `open_issues` items have `number`, `title`, `labels` (list of `{"name": …}`); returns new registry text and `{"open": N, "added": [nums], "closed": [nums]}`.
  - `main(argv: list[str] | None = None) -> int` — CLI: `python scripts/registry_refresh.py [--repo R] [--registry PATH] [--input JSON_FILE] [--today YYYY-MM-DD]`; without `--input` runs `gh issue list --repo R --state open --limit 300 --json number,title,labels`. Defaults: repo `ItackFPS/Find-Your-Job-With-AI-Public`, registry `docs/automation/ISSUE_REGISTRY.md`, today = local date. Writes with `newline="\n"`; prints `Registry: <N> open, +<a> new, -<c> closed`; exit 0 (1 if `gh` fails, message on stderr).
- Rules (from today's registry format, tables `## Open issues` and `## Recently closed`):
  - A row's issue number is the first `[#<n>]` in its first cell.
  - Open row still open on GitHub → line kept byte-for-byte.
  - Open issue with no row → appended to the open table: `| [#n](https://github.com/<repo>/issues/n) | <title, "|" escaped as "\|"> | <Class> | <Prio> | Pending investigation | — | — | — | <today> |`; Class from labels: `bug`→`Bug`, `enhancement`→`Enhancement`, `question`→`Decision`, else `—`; Prio = title prefix `[P0]`–`[P3]` without brackets, else `—`.
  - Open row whose issue is no longer open → removed from the open table and inserted as the first row of the closed table: `| <issue cell> | <title cell> | Closed on GitHub (detected <today>) | — | <its "Commit on main" cell> | <today> |`.
  - Line starting `Last refresh:` → `Last refresh: <today> — open issues on GitHub: <N>, rows below: <N>.`
  - After the update, if open-table rows ≠ N → raise `ValueError` (main prints it, exit 1, file not written).

- [ ] **Step 1: Write the failing tests** in `tests/test_registry_refresh.py` with a small registry fixture string (header + `Last refresh:` line + both tables, 3 open rows: #1 with a hand-written Status `Blocked (owner action): x`, #2, #3 with Commit cell `abc123`):
  - `test_keeps_open_rows_verbatim`: open = #1, #2, #3 → output open rows identical to input rows.
  - `test_adds_new_issue_row`: open adds #4 `"[P3] Foo | bar"` label `bug` → row `| [#4](https://github.com/o/r/issues/4) | [P3] Foo \| bar | Bug | P3 | Pending investigation | — | — | — | 2026-12-04 |` at the end of the open table.
  - `test_moves_closed_issue`: open = #1, #2 → #3 gone from open table; first closed row is `| [#3](…) | <title cell> | Closed on GitHub (detected 2026-12-04) | — | abc123 | 2026-12-04 |`.
  - `test_updates_last_refresh_line`: line reads `Last refresh: 2026-12-04 — open issues on GitHub: 2, rows below: 2.` for open = #1, #2.
  - `test_main_reads_input_json_and_reports`: `--input` file + `--registry` tmp file → stdout `Registry: 4 open, +1 new, -0 closed`, file has LF only.
  - `test_main_gh_failure_exit_1`: monkeypatch `subprocess.run` to raise `CalledProcessError` → return 1, registry file unchanged.
- [ ] **Step 2: Run** `python -m pytest tests/test_registry_refresh.py -q` → FAIL (module missing).
- [ ] **Step 3: Implement** `refresh` and `main` in `scripts/registry_refresh.py`.
- [ ] **Step 4: Run** `python -m pytest tests/test_registry_refresh.py -q` → pass; then a dry check on the real file: `python scripts/registry_refresh.py --input <scratch>/open.json --registry <scratch>/copy.md` where `open.json` is `gh issue list --repo ItackFPS/Find-Your-Job-With-AI-Public --state open --limit 300 --json number,title,labels` and `copy.md` a copy of `docs/automation/ISSUE_REGISTRY.md` → prints a plausible summary (expect +#337, +#338 new; registry said 38 rows on 2026-12-02); inspect the diff of the copy; do not commit the copy. `ruff check` on both files clean.
- [ ] **Step 5: Commit** `feat(dev): refresh the issue registry from GitHub in one command`.

### Task 3: Skill and agent files follow the size levels and use the scripts

**Files:**
- Modify: `.claude/skills/issue-run/SKILL.md`
- Modify: `.claude/agents/issue-implementer.md`
- Modify: `.claude/agents/strategy-red-team.md`
- Modify (only where they now contradict): `docs/automation/README.md`, `docs/automation/DESIGN.md`
- Add: the spec and this plan (`docs/superpowers/specs/…`, `docs/superpowers/plans/…`)

**Interfaces:**
- Consumes: CLIs from Task 1 and Task 2 exactly as specified there.

Edits (keep each file no longer than today; replace text, do not stack new rules on old ones):

- [ ] **Step 1: SKILL.md**
  - Replace the "Small tasks skip the Red Team" paragraph and the "one bug issue at a time" sentence with the size table (Global Constraints) and: "The orchestrator states each issue's size in the question round; the owner may change it. Work outgrowing its size → stop and ask which level."
  - Step 1 (registry): "Run `python scripts/registry_refresh.py`; check its summary line." Refresh at session start and end only (remove "after every push" here and in step 11.4).
  - Step 2: "Batch: all eligible Small issues, investigated together (one `investigate` dispatch per issue, can run in parallel), questions asked in one round (step 4), then implemented and pushed one at a time, each through steps 7, 9, 10. Medium and Big: one issue at a time."
  - Step 6: header note "Medium: 1 round, at most 2; only high-severity findings block approval. Big: as below (max 5). Small: skip."
  - Step 8: "Big only." Medium and Small: orchestrator reads the whole diff and reruns targeted tests.
  - Step 6/8 records: "Log the findings with one disposition line each; do not copy verdicts verbatim."
  - Step 7: replace the full-suite paragraph with: "Evidence is targeted tests plus, when the change touches shared `src/` code or risk is not low, `python scripts/compare_failures.py --run`; its line must be `OK: …`. No base-copy run. If it says `NO BASELINE`, run `--run --update` once in a clean `origin/main` worktree, commit the list with the session-end bookkeeping commit."
  - Step 9 push gate: Red Team item applies to Big only; for Medium, plan approval recorded; for all, `compare_failures` `OK` line when it was run.
- [ ] **Step 2: issue-implementer.md**
  - `investigate` step 5: add "and its size: Small / Medium / Big per the skill's size table, with the reason."
  - `implement` step 3: replace the full-suite sentence with `python scripts/compare_failures.py --run` (when shared code or risk not low); report its one line; never run the suite on a base copy.
- [ ] **Step 3: strategy-red-team.md** item 17: local evidence = targeted tests at `head_sha` plus the `compare_failures` line when the plan requires it; no base-copy suite run. Add: "Medium tasks: plan mode only; report only findings that matter; only high severity blocks."
- [ ] **Step 4: Check** `grep -n -i "after every push\|one bug issue at a time\|archive\|base copy" .claude/skills/issue-run/SKILL.md .claude/agents/*.md docs/automation/README.md docs/automation/DESIGN.md` → no line contradicting the new rules (fix any). `wc -l` of the three files ≤ today's (243 / 97 / 193).
- [ ] **Step 5: Commit** `docs(automation): scale /issue-run review by task size and use the new scripts` — files above plus spec and plan.

### Task 4: Windows known-failures baseline

**Files:**
- Create: `docs/automation/known-failures/windows.txt`

- [ ] **Step 1: Run** in a clean detached `origin/main` state of this worktree (stash nothing; use a second worktree at `origin/main` if this one has commits): `python <this worktree>/scripts/compare_failures.py --run --update --known-dir <this worktree>/docs/automation/known-failures` (~30 min, run in background) → `UPDATED windows: <n> known failures`.
- [ ] **Step 2: Check** the list: every id plausibly environment-caused (model download, CRLF hash tests in `test_upgrade_config_migration`); anything else → report to the owner before committing.
- [ ] **Step 3: Commit** `test(dev): record known Windows test failures`. The Linux/cloud list is created on the first cloud `/issue-run` (skill step 7 rule).

### Finish

- [ ] Run `python -m pytest tests/test_compare_failures.py tests/test_registry_refresh.py -q` → pass.
- [ ] Owner decides how it lands: push to `main` (the public repo's current flow) or a PR.
