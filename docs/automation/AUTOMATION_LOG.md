# Automation log

Append-only record of significant actions, decisions, failures and completed work by the
`/issue-run` workflow. Newest session at the bottom. One line per action; link issues and PRs.

## 2026-12-01 — system set-up (issue #333)

- Audit: repo `ItackFPS/Find-Your-Job-With-AI-Public` (public), `origin/main` 5c219b2. Ruleset
  `Protect main` (PR required, checks `test`/`frontend`/`gitleaks`), auto-merge off. Owner's main
  checkout has private-repo `main` history → never used; all work in
  `FYJ-workspace/public-repo-worktrees/`.
- Owner chose state in repo (`docs/automation/`); approved the design with conditions C1–C5.
- Created issue [#333](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/333),
  branch `feat/333-issue-automation`.
- Registry generated from GitHub: 51 open issues, 51 rows. Existing PRs #327–#332 set to
  "Red Team review (existing PR, C2)". #262/#263/#264 marked owner-only.
- Imported 6 confirmed owner decisions with sources; 1 open question (who merges #330).
- CI blocker found on #334: required `frontend` check failed at `npm audit` — react-router
  advisories GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj (high), GHSA-mjj8-rxh9-q8f5 (medium),
  published 2026-12-01; every PR affected. Creating a tracking issue was refused by the
  permission check → recorded as a proposed issue awaiting the owner; fixed on a no-issue branch
  (CLAUDE.md §11.2 trivial path).
- [PR #335](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/335): react-router(-dom)
  7.18.2 → 7.18.7. Red Team plan review round 1 APPROVE (one factual correction applied:
  dev → devOptional flips); final review APPROVE at 627005a (verdict posted as PR comment). C4 check
  passed (base repo/main, head == reviewed SHA). **Merged** 2026-12-01 as `28e9596`
  (`--squash --match-head-commit`). `main` merged into #334.
- #275 (validation issue): plan by implementer (race in the test: fake pipeline sleeps 0.05 s,
  `complete_run` overwrites `use_ai`; 16/50 failures on main). Red Team plan review round 1
  APPROVE with independent harness (12/30 baseline failures, gated fix 50/50, mutation still
  fails). Process deviation: reviewer opened the plan before its own investigation (disclosed) →
  agent file tightened (commit cdea7be on #334).
- Lifecycle validation note: no Red Team rejection occurred on the first three reviews; both
  plans were approved honestly with evidence (no rejection quota, owner condition C1).
- [PR #336](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/336) (#275): implemented
  test-first (Event gate instead of 0.05 s sleep; 30 s timeout adopted from the Red Team nit).
  Evidence: 50/50 in-process, 10/10 fresh processes, slowed read 20/20, mutation still fails,
  full suite locally 5771 passed / 2 known CRLF-only failures in 31 min 19 s. Final Red Team
  APPROVE at 03bfead (own harness: 50/50, 0.5 s slowed read 10/10, mutation 3/3 fail). C4 passed.
  **Merged** `140546d`; #275 closed by the PR. Lifecycle validated end to end.
- [PR #327](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/327) (#320, existing PR,
  C2): issue re-checked valid on main; `main` merged in (2088484). Combined Red Team review round 1
  **REQUEST_CHANGES**: the reactivation toast promised collection for Indeed/HelloWork, which
  also need their choice switch (`src/app_settings.py:107`) — verified by the orchestrator.
  Implementer revised test-first (e2d05d6: conditional wording naming the switch; neutral text
  when the source is not set up). Round 2 review in progress.
- Skill: existing PRs get one combined Red Team review (PR body + acceptance criteria as the plan);
  full local suite (~30 min here vs ~6 min CI) only for shared `src/` or non-low-risk changes.
- #327 round 2 APPROVE → C4 passed → **Merged** `1118225`; #320 closed.
- [PR #328](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/328) (#321, existing PR):
  combined review APPROVE → C4 passed → **Merged** `2b3c59c`; #321 closed. Reviewer grepped the
  PR head before writing its own investigation (disclosed) → agent file: search `origin/main`.
- [PR #329](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/329) (#322): round 1
  REQUEST_CHANGES (unused budget, unreached slugs) and round 2 REQUEST_CHANGES (budget is per
  attempt, not per scan run) → implementer revised the plan twice; round 3 plan review running.
- [PR #332](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/332) (#260): round 1
  REQUEST_CHANGES (recorder-level gate test, batched purge, docs) → 3044b5e, 99930b9, 219e2cf.
  Round 2 **APPROVE** at 219e2cf (mutations M1/M2 caught; 184 MB WAL probe 11 MB peak), posted as
  PR comment. **Merge held**: #260 Q2 (fresh-install backup copy) awaits the owner.
- #330 and #331: `origin/main` merged in (fe4bf6b, 321271c). #330 is not auto-merged (#323 Q4).
- Skill fix: `gh pr view` has no `baseRepository` field; C4 now checks `url` + `isCrossRepository`.
- Registry fix: closed rows had been inserted at the top of the open table; moved to "Recently
  closed". 48 open issues == 48 rows.

## 2026-12-02 — workflow change and batch 2026-12-02

Owner decisions (chat, 2026-12-02), applied to CLAUDE.md and the `/issue-run` skill: work directly
on `main` (no branches, no PRs; "Protect main" ruleset deleted by the owner); owner questions are
asked in chat, not written to `ISSUE_DECISIONS.md`; all questions first, then one plan; the Red Team
reads as a newcomer, asks until nothing is open, and runs a claudex-loop style loop (same reviewer
resumed, findings with ids/severity, dispositions per finding, approval bound to the plan hash or
head SHA, max 5 rounds; Claude reviewer only); from now on one bug issue at a time.

- Open PRs #329, #330, #331, #332 squash-merged on the owner's instruction ("close the active pr if
  they are done"); #334 merged on "squash every branch into main". #332 was merged while #260 Q2 was
  still open; the owner then answered Q2 ("Only when needed"; follow-up: upgrades with a journal
  younger than 90 days get "No copy"). Follow-up pushed as 65a0aed (plan R1 APPROVE; implementation
  R1 APPROVE, low findings: test assertion wording, docs/docstring wording).
- Batch #324, #274, #268, #266, #325, #283 — owner answers quoted in
  `plans/integration-2026-12-02.md` (A.5/A.6). Plan review: R1 REQUEST_CHANGES (3 high: Spring
  framework path re-adding java; lab/evaluation bundles without presets; end event published before
  the runner frees its slot — plus 1 medium, 11 low), all 15 accepted; R2 APPROVE (F16, F17 low).
  Implementation reviews, all round 1 APPROVE:
  - #324 `8ca39e1` (plan commit `efedd08`) — no findings.
  - #274 `38d97d3` — no findings; two deviations accepted.
  - #268 `c3ccac6` — low F18 (decision delete not re-checking the jobs row), F19 (repeated backup
    copies if the delete keeps failing), F20 (three extra probe tests).
  - #266 `6fd9eb7`, `79419a2`, `b260b9b` — low F21 (orchestrator wiring only covered by E2E tests,
    which need the semantic model), F22 (R-pattern docstring wording), F23 (titles whose job word is
    outside the list, e.g. "Team Leader Java", no longer checked — documented in ADR 0029), F24
    (comment on PROMPT_VERSION vs build_prompt_v2). #266 stays open until the owner creates the
    follow-up issue for moving the IT word list (AC2).
  - #325 `ce5eb5d` — no findings; byte-identical old/new parity probe over 14 filter sets;
    dashboard 6.7 s → 0.29 s on 7,000 offers.
  - #283 `02484c2`, `fd404a5` — low F25 (run_id guard of the fast poll untested); end event → slot
    released 0.019 s, worst case ≈ 0.9 s.
- Local full suite at every push: the same 46 pre-existing failures (semantic-model download
  blocked by this container's proxy, plus environment-specific tests); CI green on main.
- Proposed follow-up issues (owner to decide): move the IT word list to `config/presets/it.yaml`
  (#266 AC2); IT skill tags on non-IT offers (normalize fallback); #268 F18–F20; #266 F22/F24 and
  #260 wording; optionally more role words ("leader", "chef de projet").

## 2026-12-03 — /issue-run for #258

- Triage: every acceptance criterion already met on `main` — `VALIDATED_COLLECTORS` =
  france_travail, france_travail_web, indeed, hellowork with validation records in
  `docs/collector-validation.md` (#326 `5c219b2`, #330 `0ba80b7`); Settings reactivation via
  `POST /api/collection/reactivate` with tests (#327 `1118225`). No worktree, plan or review needed.
- Owner, 2026-12-03, "Should I close #258?": "Close it (Recommended)". Closed with a comment
  listing the delivering commits.
- Follow-up issues question: owner answered "i don't know fix everything …" — clarification given
  in chat; pending.

## 2026-12-03 — Follow-ups, item 1: move the IT word list to `config/presets/it.yaml` (#266 AC2)

- Owner, 2026-12-03: "then yes do the change" for the four follow-ups (1 word list, 2 IT skill tags on
  non-IT offers, 3 #268 F18–F20, 4 wording + F25 test), one at a time. No GitHub issues created.
- Owner, 2026-12-03: "don't go though red team for small task like moving word list". The
  investigation showed ~250–400 lines over ~10 files; asked again:
  - Review: "Full review".
  - Scope: "Main list only (Recommended)" — the smaller IT-leaning lists (`_GENERIC_NON_TECH_TOKENS`,
    `_DOMAIN_FAMILY_SYNONYMS`, `_TECHNICAL_CONTEXT_CUES`) stay in code for a later task.
  - Older preset copies without the list: "Use the app's list (Recommended)" (fallback to the shipped
    presets, with a warning).
  - #266: "Yes, close #266 (Recommended)".
- Orchestrator technical choices (behaviour-preserving, not owner questions): AI "known" check keeps
  families/aliases for every profile as today; R/.NET rules moved exactly (no widening); presets hash
  in the strategy manifest left for a follow-up.
- Plan `docs/automation/plans/issue-266-ac2-plan.md`: R1 REQUEST_CHANGES (F1–F12: 4 medium, 8 low, all
  accepted), R2 REQUEST_CHANGES (F13 medium, accepted), R3 APPROVE at sha256 77b75ba2….
- Implementation: `cdb45cf` (golden + generator), `39e735f` (move), `b6f89cf` (docs, `Closes #266`);
  golden byte-identical before/after under PYTHONHASHSEED 0/1/2; full suite 46 failed (pre-existing
  baseline), none new. Rebased onto ac8fbbc (log-only), range-diff identical, pushed 2026-12-03.
  #266 closed by the push. Open low F14 (identity assert in `test_non_gate_profile_gets_no_vocabulary`
  depends on path string equality) → item 4.

### Red Team verdict — round 1 (implementation), reviewed 212c2c6 (= b6f89cf after rebase)

VERDICT: APPROVE
MODE: implementation
ISSUE: #266
ROUND: 1
PLAN_SHA256: b744f8b7d29e02550ae582fdbc1379cc82e8925e8e7061dfa40dce38a4260ea0. This is the plan as committed in 212c2c6; it is the approved plan 77b75ba… plus the appended round-2/3 verdicts and dispositions.
REVIEWED_SHA: 212c2c6d9b29183a3bd02856e6404605bc0ee68d. The worktree is at this commit, the remote is `ItackFPS/Find-Your-Job-With-AI-Public`, there are no uncommitted changes, and `import src` resolves inside the worktree.

The word-list move changes no gate decision. The golden file is the same whether built before or after the move, under three hash seeds, and the full suite shows no new failure.

## What I understood
**Problem:** the requirements gate's IT technology word list was hard-coded in `src/requirements/principal_skill.py`. The task is to move it into `config/presets/it.yaml` without changing any decision (#266 AC2 and AC3).

**Implementation:**
- **b31783a** adds the golden file, the equivalence test and the committed generator.
- **c38bcb3** does the move:
  - the list goes into `it.yaml` under `requirements.technologies`;
  - new `vocabulary.py`;
  - per-preset loading plus the app-list fallback in `presets.py`;
  - the vocabulary is passed through `principal_skill`, `extractor`, `llm_corroboration`, the orchestrator and the evaluation runner;
  - the AC3 test and the loader tests are added.
- **212c2c6** updates ADR 0029 and `docs/architecture.md`, adds the plan, and closes #266.

## Earlier findings
- F1–F13 (plan rounds): all were resolved in the plan. I checked each one again in the code:
  - **F1:** `vocabulary.py:74-97` builds no pattern from an empty list, and every word goes through `re.escape`. `test_empty_role_word_lists_match_nothing` covers it.
  - **F2:** variants are stored as `frozenset` (`vocabulary.py:37-38`).
  - **F3:** the generator is committed in commit 1, with the regeneration rule in its docstring.
  - **F6:** `variants_of` is at `vocabulary.py:104-106`. The merge rules are at `:220-252`.
  - **F7:** every call site passes the vocabulary. See item 17.
  - **F8:** the AC3 test handles both `Assign` and `AnnAssign`, explains why role words and aliases are not scanned, and gives a clear failure message.
  - **F9:** done (docs diff and the comment at `principal_skill.py:47-48`).
  - **F10:** done (`it.yaml` header).
  - **F11/F13:** the negative probes are js, node, nodejs and three role words.
  - **F12:** the warning text matches the plan.

## Findings
- **F14** · kind: completion · severity: low · issue: #266 · where: `tests/test_preset_vocabulary.py`, `test_non_gate_profile_gets_no_vocabulary`, the last line.
  - **What:** `technology_vocabulary(_DEVOPS, CONFIG) is IT.technologies` only holds when `str(CONFIG)` and `str(DEFAULT_CONFIG_DIR)` are the same string. The preset cache is keyed by that string.
  - **Why it matters:** `CONFIG` is `Path(__file__).parent.parent / "config"`, which is not resolved, while `DEFAULT_CONFIG_DIR` is resolved (`presets.py:29`). With a symlinked checkout, or a Windows drive letter in a different case, the two strings differ. Each path then gets its own cache entry and object, and the identity check fails even though the content is the same.
  - **Evidence:** reasoning from `presets.py:29` and `:185`. The test passes here.
  - **Fix (optional):** compare content instead, e.g. `assert technology_vocabulary(_DEVOPS, CONFIG).known_technologies == IT.technologies.known_technologies`.

## Questions I answered myself
- **Is the golden file unchanged after commit 1?** Yes. `git diff --quiet b31783a HEAD -- tests/test_technology_vocabulary_equivalence.py tests/fixtures/technology_vocabulary/golden.json scripts/build_technology_vocabulary_golden.py` reports no difference.
- **Does the fixture match the old code under several hash seeds?** Yes:
  - I exported 8985d0f with `git archive` and added commit 1's generator.
  - I ran the generator with `PYTHONHASHSEED` 0, 1 and 2.
  - All three outputs are byte-equal (`cmp`) to the committed `golden.json`.
- **Does the new code give the same output under several hash seeds?** Yes. Running the generator at HEAD with seeds 0, 1 and 2 also gives output byte-equal to `golden.json`.
- **Was commit 1 green on its own tree?** Yes. I exported b31783a; `test_technology_vocabulary_equivalence.py` gives 16 passed under seeds 0 and 1.
- **Do the new tests fail on the commit-1 tree?** Yes. HEAD's `test_preset_vocabulary.py` errors at collection there, because `app_technology_vocabulary` and `vocabulary` do not exist yet.
- **Does any code outside the word list still use `KNOWN_TECHNOLOGIES`, `_CORE_LANGUAGES` or `_LANGUAGE_FAMILIES`?** No, grep of `src/`, the ADR and `docs/architecture.md` finds none. `technology_gate_applies` is kept, and only tests call it now.
- **Do the title results match for a few spot checks?** Yes, at HEAD:
  - "Développeur Rust" with a python profile → `['rust']`
  - "Ingénieur R&D Java" → `['java']`
  - "commercial planet.net" → `[]`
  - "Développeur.net" → `['.net']`

## Checklist
0. **Can a newcomer follow it?** Yes. The code follows the approved plan; naming differences are listed in item 15.
1. **Problem understood?** Yes, and it matches the plan.
2. **Root cause backed by the code?** Yes: the tables are deleted from `principal_skill.py` and are now in `it.yaml` (diff).
3. **Fixes the cause, not a symptom?** Yes. The algorithm only reads `TechnologyVocabulary`; no IT words remain in `src/requirements`, which the AC3 test enforces and which passes.
4. **Simpler option?** No simpler design meets AC2; this follows the approved plan.
5. **Regressions; which callers were checked?** All fine. The callers that pass no vocabulary resolve to the app list:
   - `normalize.py`
   - the `jobs.py` and `skills.py` API routes
   - `skillgraph/graph.py`
   - `extractor_agreement.py`
   - the scripts
   - about 80 test constructors

   The orchestrator and the runner pass the profile's vocabulary.
6. **Contracts:**
   - `DiscoveryPreset.technologies` is a new field with a default of None.
   - The new parameters (`vocabulary=None`) are optional.
   - `KNOWN_TECHNOLOGIES` is removed; nothing imported it.
   - No change to the database, API, or scoring output.
7. **Security:**
   - The YAML is read with `safe_load` through the existing `_read_yaml`.
   - Every word is passed through `re.escape` (`vocabulary.py:26,80,87,94,99`).
   - Wrong value types are dropped (`_words`), never raised.
8. **Edge cases:**
   - Empty lists build no pattern (tested).
   - A vocabulary without the R or .NET rules does not crash (tested).
   - Bad types in the YAML are dropped.
   - A gate preset without a list falls back to the app's list with a warning (tested with caplog).
   - Order does not depend on the hash seed (3 seeds identical).
9. **Migration:** a preset copied from an older `it.yaml` falls back to the app list with a warning. No database change.
10. **Tests:**
    - **Targeted run at HEAD:** 474 passed, 1 warning (pre-existing pytest deprecation). The run covered `test_technology_vocabulary_equivalence`, `test_preset_vocabulary`, `test_principal_skill_profession_scope`, `test_requirement_benchmark`, `test_hard_filter_profile_adaptability`, `test_requirements_gate_llm_upgrade`, `test_g_mo_t_gate`, `test_api_jobs_stats`, `test_skill_graph` and every `test_hard_filter_*`.
    - **Full `-m "not network"` suite at HEAD:** 46 failed, 5765 passed, 51 skipped.
    - **Full suite at base 8985d0f** (a `git archive` copy): 49 failed.
    - **Comparison:** HEAD's failures are a subset of base's. The 3 extra base failures (`test_config_files::test_local_config_files_are_gitignored`, `test_secret_temp_files` ×2) come from the copy having no `.git`. HEAD's 46 failures are all pre-existing:
      - `test_phase3_semantic_matching` (24) and `test_multilingual_semantic` (13): model download blocked;
      - `test_e2e_controlled_pipeline` (3), `test_decision_audit_query_plan` (2) and `test_pipeline_stage_progress` (2);
      - `test_api_peer_guard` (1) and `test_lab_promotion_authority` (1).
    - **Lint and types:**
      - `ruff check` on the changed Python files passes.
      - `mypy` on `vocabulary.py`, `principal_skill.py` and `presets.py` reports 11 errors in `presets.py`. The same 11 occur at base, so there are none new.
11. **Stage boundaries:** loading stays in discovery/presets and matching stays in requirements. `vocabulary.py` uses only the standard library, and the cross-package imports are lazy.
12. **Scope:** 16 files (configuration, source, scripts, tests, docs).
    - The non-test source change is about 400 lines, as the plan stated up front.
    - The data moves into `it.yaml` (+95 lines).
    - Nothing outside the plan's file list is touched, apart from the `jobs.py` docstring, which the plan allowed.
13. **Other issues:** origin/main is ac8fbbc, which only changes the automation log, so there is no conflict. Follow-ups are listed in the plan.
14. **Hides problems?** No.
    - No test was skipped or weakened.
    - The existing tests are unmodified, except `test_preset_vocabulary.py`, which only gained new tests.
    - The pre-existing hash-seed dependence is reported in the plan.
15. **Diff vs plan — deviations, all justified:**
    - Names: `_vocab` became `resolve_vocabulary`, and `EMPTY` became `EMPTY_VOCABULARY`.
    - `_words` also accepts a bare string as a one-word list, which is more tolerant.
    - The free-text patterns are stored sorted; the output was already sorted.
    - `merge` of a single vocabulary returns the same object, which is the identity the plan specified.
    - The commit-1 golden imports `KNOWN_TECHNOLOGIES` inside a try/except so the same script runs before and after the move.

    No behaviour deviation.
16. **Every hunk required?** Yes. There is no debug code, data, or personal config. The `jobs.py` change is a docstring only.
17. **Local evidence at head_sha:** the targeted tests pass, the full suite has no new failure versus base, and the §5 call-site grep shows the vocabulary passed at every call:
    - `extractor.py:257, 262, 301-302, 543, 608-615, 677-684`
    - `llm_corroboration.py:238`
    - `principal_skill.py:248, 273, 282, 284`

## What I tried that did not break it
- Rebuilt the golden file on the old tree and the new tree under three hash seeds: all byte-identical.
- Compared the framework dedupe (by name) with the old tuple comparison: equivalent with the shipped data, because java, ruby and dart each have exactly one spelling.
- Compared the R and .NET rule order (language loop → role-adjacent → framework → attached suffix): the same order as the old code.
- Checked that the alias map gives the same result as the old `elif` chain, since the keys are distinct.
- Checked that both `technology_gate=False` and the default constructor still get the app list for the AI "known" check.
- Ran the AC3 scan rules against the real top-level names in `src/requirements`.

## Coverage
- **Diffs (8985d0f..212c2c6)** of `config/presets/it.yaml`, `src/discovery/presets.py`, `src/evaluation/runner.py`, `src/pipeline/orchestrator.py`, `src/requirements/extractor.py`, `src/requirements/llm_corroboration.py`, `src/api/routes/jobs.py`, `tests/test_preset_vocabulary.py`, `docs/adr/0029…` and `docs/architecture.md`.
- **Read in full:** `src/requirements/vocabulary.py`, `src/requirements/principal_skill.py` (lines 20-316), `scripts/build_technology_vocabulary_golden.py` and `tests/test_technology_vocabulary_equivalence.py`.
- **Commit messages** of all 3 commits.
- **Scratch work** under `/tmp/claude-0/-home-user-Find-Your-Job-With-AI-Public/55aef51b-7fd4-55b9-8792-9c7376ece459/scratchpad/`:
  - golden copies: `rt/g/{base,head}-{0,1,2}.json`
  - full-suite results: `rt/head_full.txt` and `rt/base_full.txt`
  - exported trees: `base/` (8985d0f) and `c1/` (b31783a)

## Residual risks / not verified
- CI has not run; it runs after the push.
- The CRLF behaviour of `golden.json` on Windows is not tested here. The test parses JSON, so line endings should not matter.
- F14's identity check could fail in a symlinked or differently-cased checkout. It is a low-severity test-robustness issue only.
- Performance was not measured. The vocabulary is cached and built once per run, so I expect no cost.

## 2026-12-03 — Follow-ups, item 2: IT skill tags on non-IT offers

- Cause: `src/pipeline/normalize.py:145-146` tags description words from the IT technology list on
  every offer without source skills, whatever the profile (repro: nurse offer mentioning SAP → `['sap']`).
- Owner answers, 2026-12-03:
  - Who decides: "By your profile (Recommended)" — tag only when `technology_vocabulary(profile)` applies.
  - Saved offers: "Let them fade (Recommended)" — no cleanup, no display filter.
  - No profile loaded: "No tags (Recommended)".
  - Common-word false positives (Express, Shell, Spring…): "Later, separately (Recommended)".
- Small task (one package, ~30 lines, no contract change): no Red Team, per the owner's 2026-12-03 rule.
- Proposed separate issues: HelloWork staging drops `skills` (`src/hellowork/staging.py:574-630`);
  common-word false positives in free-text tagging.
- Item 2 pushed: `a429a9d` fix(pipeline) — description tags only with the profile's technology list
  (none for a non-IT profile or no profile). Small task, no Red Team; orchestrator read the diff,
  89 targeted tests passed; implementer's full suite: same 46 pre-existing failures.

## 2026-12-03 — Follow-ups, items 3 and 4 (small tasks, no Red Team)

- Item 3 (#268 F18–F20): `19c4ecb` fix(storage) — decision delete re-checks the `jobs` row; a retry
  after a failed delete reuses the existing `orphan-repair` copy that still holds every decision to
  delete (never while an erasure is pending); 5 tests (F18/F19 failed before). `Refs #268`.
- Item 4: `e771d1e` docs (#260 F2/F3, #266 F22/F24 wording), `e73ad9a` test (#260 F1 marker check,
  #266 F14 content instead of identity), `1d4d647` test(frontend) (#283 F25 run-id guard; fails with
  the guard mutated). `Refs #260/#266/#283`.
- Proposed separate issues (not created): common-word false positives in free-text tagging
  (Express, Shell, Spring, Rest, Cloud, API); HelloWork staging drops `skills`; remaining IT words in
  `src/esco/loader.py`, `src/pipeline/scoring.py`, `src/pipeline/filter.py`; small corroboration lists
  in code; presets missing from the strategy manifest hash; `presets/*.local.yaml` loaded as presets;
  hash-seed order dependence in `_extract_skill_importance`.
- Owner, 2026-12-03, on the proposed follow-ups: "the 1,2" → created #337 (common-word tags) and #338 (HelloWork staging drops skills).

## 2026-12-04 — /issue-run: bugs by priority (#277, #279, #287, #288, #337, #338)
Owner answers, 2026-12-04 (chat):
- Push target: "main (Recommended)".
- #288: "12 h grace window (Recommended)" — completed run within 12 h before daily time counts for the new period; manual/adopted runs too; failed runs don't count; fixed constant.
- #337: "Hybrid (Recommended)" — exclude noise words (echo, fiber, gin, tokio, next, ts, assembly, groovy, electron, jakarta); context-gate spring, express, rails, play, helm, shell, rest, spark. Golden: "Yes, regenerate (Recommended)".
- #337/#338 stored tags: "Let them fade (Recommended)" — no backfill.
- #287: "Fix, all 4 collectors (Recommended)" — removed-scope offers carried, expire as stale; pre-fix offers keep source-level counting until seen again.
- #279: "Plain text + disable scan (Recommended)" — empty-state text without link while frozen; Scan now/Resume disabled while HelloWork frozen; Pause enabled.
- #338: "Derive at run time (Recommended)" — guard vocabulary None.
Sizes: #277 S, #279 S, #288 S, #338 S, #337 M, #287 B.
- #287 follow-up, owner 2026-12-04: partly read source → "No, keep today's rule (Recommended)".
- Environment: Linux cloud session; `D:/fyjc` absent (used `python`); `scripts/registry_refresh.py` fails here (`gh issue list` is GraphQL, refused) → registry rows moved by hand, open count checked via REST (31 = 31). `compare_failures.py`: NO BASELINE for linux; full suite run by hand instead: 46 failures, all environmental (42 semantic model downloads blocked by proxy, decision_audit_query_plan x2, lab_promotion_authority x1, api_peer_guard x1), same set on every change.
- Pushed to main:
  - #277 `26a3410` fix(ai) — ensure_columns instead of swallowing OperationalError (Small).
  - #279 `e468691` fix(frontend) — freeze-aware empty-state link and HelloWork Scan/Resume (Small).
  - #288 `75b471e` fix(scheduler) — COMPLETED_RUN_GRACE 12 h (Small). Note: by the owner's rule a manual/retry run completed after 20:00 also covers the next 08:00 period.
  - #338 `b0b8e82` fix(pipeline) — tag staged HelloWork offers at run time (Small).
  - #337 `4c4d2d5`, `f942b72` — free_text_context + exclusions; golden diff: cases 138 (rails), 151 (assembly) lost. Red Team plan round 1 APPROVE (medium; F1–F6 non-blocking, dispositions in plan).
  - #287 `c460018`, `fd167c4`, `791ec1e`, `19a2d83` — per-scope expiry misses. Red Team plan: R1 REQUEST_CHANGES (F1–F7), R2 REQUEST_CHANGES (F8, F9), R3 APPROVE (F10 low); implementation R1 APPROVE at 4740f74 (F11 low, optional: greenhouse/lever `_collect_*` return True after the max_jobs cap; no effect). Clean rebase onto f942b72, identical range-diff → pushed 19a2d83.
- Proposed separate issues (not created): Dashboard maps every start-run 409 to "already running" (also the freeze refusal); Onboarding's startRun after setup not checked against the freeze; #337 follow-up: title role words as an extra context qualifier; #287 follow-up: count misses for completely read scopes of a partially read source (owner said keep today's rule for now); a Linux known-failures baseline for compare_failures; registry_refresh.py via REST for cloud sessions.

## 2026-12-05/06 — /issue-run: #343 Profil (owner picked D)
Owner answers, 2026-12-05 (chat):
- Q1 old fields: "Keep and force (Recommended)".
- Q2 no-home path: "the profil has a home address just no remove priorité de lieu" → section removed from the UI, hidden no-home fallback code untouched (follow-up).
- Q3 télétravail checkboxes: "Remove them (Recommended)".
- Q4 diploma list: "6 levels (Recommended)".
- Q5 diploma in progress: "Drop it".
- Q6 multi-entry education: "On next save (Recommended)".
- Q7 onboarding: "Fix + add the list (Recommended)".
- Q8 Parcours pro: "Yes, UI-only (Recommended)".
Size: Big (contract change, ~620 lines). Red Team plan: R1 REQUEST_CHANGES (F1–F3 medium, F4–F8 low, all accepted), R2 APPROVE at 270dd8af (F9 low cosmetic). Implementation R1 APPROVE at c2d6d24 (F10 low: picking an already-held level keeps its name, e.g. "BTS"; F11 = F9).
- Commits 26af89a, 2454652, 5273249, 324830e, c2d6d24 (Closes #343). compare_failures: `OK: no new failures (2 known, 0 now passing)`; frontend 442 tests, tsc, lint, build ok.
- Push to main denied to the agent by the auto-mode classifier → owner pushed c2d6d24 on 2026-12-06; #343 closed.
- Proposed follow-ups (not created): delete the hidden no-home location path (Priorités de lieu data, scoring tier, FT fallback); GET /api/profile returns stored instead of forced values for hidden fields; dead v1 Profil branch and unused `experience_years()` / `years_override` (#276).

## 2026-12-07 — /issue-run #345 (pages)
Owner answers, 2026-12-07 (chat):
- Order: "Now, minus dashboard slim (Recommended)" — F6, F5, F4, F1a, F3, F2 now; F1b (Dashboard slim, HelloWork card, live view move) after #344's next push.
- Review: "Per push (Recommended)" — F6/F5/F4/F1a Small; F2 Medium; F3 Medium (deletion only).
- F1 Dashboard: "Today card + button (Recommended)" — Today card, Lancer la recherche, header counts, one 'Recherche en cours — <étape>' line linking to Recherches.
- F1 live view: "Dashboard's rich card (Recommended)" — moves to Recherches, AI stages that did not run hidden.
- F2 content: "Short version (Recommended)" — top 10 skills (vous l'avez / à acquérir), top 5 to acquire, latest search's rejection reasons in French; drop tools, rings, score distribution, title categories, 60-row list, window buttons (fixed 90 days). Placement: "Main menu (Recommended)".
- F3: "UI only, keep APIs (Recommended)", "Remove self-monitoring alerts card", "Close #295", "Remove /design dev page".
- F4/F6: "'Interrompue', /welcome harmless (Recommended)".
- F1a: "Friendly names (Recommended)".
- F4 8,380 s: "Fix display, follow-up (Recommended)".
- Investigation: F1 partly done (Today card exists; wrong counts: carried offers missing from validation input / per-source rejected; TodayCard counted only failed), F2/F3 not started, F4 interrupted runs get completed_at at recovery (runs.py recover_stale_runs), F5 `<main>` flex min-width:auto, F6 update_onboarding defaulted completed=False over a derived state. #344 push B pending → F1b deferred.
- Pushed to main (all `Refs #345`):
  - Small (orchestrator read the diffs): `3db7cd5` F6 fix(api) onboarding stays finished; `1aa416d` F5 fix(frontend) minWidth 0 on main (Chromium 800 px: doc 1021 → 800 px); `9283e97` F4 durations "2 h 19 min", "Interrompue", no ids; `a2ec782` F1a carried offers in validation/funnel/rejected, TodayCard counts failed+partial, friendly names, link to Recherches.
  - Medium (plan issue-345-plan.md, Red Team plan R1 APPROVE at e0ec2f25; F1, F2 medium + F3, F4 low non-blocking, all accepted in Dispositions — round 1): `65acfd2` refactor api/skills.ts; `45a6d9c` F3 remove Qualité, Labo, OpsAlerts, /design (352 keys); `2b8cda9` F2 one Compétences page in the main menu, /stats → /skills, "Autre motif" fallback, LLM rejections labelled by stage.
  - Checks: frontend 392 tests, tsc, lint, i18n, vite build; pytest onboarding/app_settings 20 passed; compare_failures not run (no Linux baseline; backend change limited to update_onboarding).
- #295 closed (not planned) per owner answer "Close #295".
- Registry: owner closed 26 issues as not planned on 2026-12-07; 27 rows moved; open 7 = rows 7.
- Proposed follow-ups (not created): catch-all route (/quality, /lab, /design now render an empty main area); stale comment frontend/src/api/journal.ts:128; GET /api/jobs/stats still computes tools/tiers/categories no screen shows (contract trim); F4 8,380 s run — owner to run `SELECT id, started_at, completed_at, status, json_extract(stats_json,'$.duration_seconds'), json_extract(stats_json,'$.post_seconds'), json_extract(stats_json,'$.stage_times') FROM pipeline_runs ORDER BY started_at DESC LIMIT 10` (read-only); TodayCard login-failed line still links to /settings; Dashboard source table still shows ids (moot after F1b).

## 2026-12-07 — /issue-run #345 F1b (Dashboard slim) — issue closed
Owner answers, 2026-12-07 (chat): "finish issue 345" (do F1b now, before #344 push B); HelloWork card: "Remove it now". F1 answers as in the entry above ("Today card + button (Recommended)", "Dashboard's rich card (Recommended)").
Size: Medium (frontend only, no contract change; ~560 non-test lines of which ~470 deletions). Plan issue-345-f1b-plan.md. Red Team plan R1 APPROVE at 1b7064d1 (F1–F3 medium, F4–F7 low, all accepted), R2 APPROVE at 6d596abc (F8 low wording, noted).
- Pushed to main: `45c863c` refactor(frontend) move the run card to components/CurrentRunCard.tsx (tests unchanged); `b3535ed` remove the HelloWork card, scannerControl, trigger/pause/resume helpers (Refs #345); `3137d5f` slim Dashboard (Today card + button + "Recherche en cours — <étape>" link), live run card on Recherches (one SSE subscription, AI rows hidden when not run, interrupted runs in French) (Closes #345).
- Checks (orchestrator rerun at 3137d5f): lint 0 errors, tsc, vitest 59 files / 384 tests, i18n 695 keys 0 unused, vite build. Chromium 1280×800, mocked API: Dashboard scrollHeight 800 (no scroll) idle and running, standard and worst-case Today card (before: 1,484–1,746 px).
- Proposed follow-ups (not created): a user-paused HelloWork scan can no longer be resumed in the app (scheduler leaves it until /api/hellowork/resume) — fold into #344, whose plan still mentions the Resume button; Recherches per-source tables (live card and history) show source ids, and collector errors (stats.errors) stay raw English; rename dashboard.* keys used by CurrentRunCard to pipeline.*; failed event from runner.py:252 carries empty stats (card shows zeros); getRun in api/core.ts now unused.

## 2026-12-07 — /issue-run #344 pushes B and C — issue closed
Owner answers, 2026-12-07 (chat): "now finish 344"; Q13 paused HelloWork scan after #345 removed its card: "Resume it (Recommended)"; review: "Red Team per push (Recommended)"; Q14 old 1.x start-up task: "Remove it at first launch".
- Plan issue-344-plan.md had been deleted by 818a22b (another session's cleanup); restored and revised for push A having landed and #345 F1b. Red Team plan R3 REQUEST_CHANGES (F12–F17 medium, F18–F24 low, all accepted), R4 APPROVE at e5fd0ca0 (F25–F28 low, applied in implementation).
- Push B (Refs #344): `33fd1d5` manual dispatch only; `e4a1661` HelloWork scan chained after the user's search (paused scans resumed, Q13); `2af807c` no start with Windows, 1.x task removed once (Q14); `f8f17b5` frontend background/daily cards, wizard step, next-run line removed; `29c2e80` docs; `8d0af50` acceptance.ps1 expects no automatic search. Implementation R1 APPROVE at 8d0af50 (I1, I2 low). CI green on 8d0af50.
- Push C: `6d063ce` I1 schtasks decoding; `644c986` I2 wording; `280d49b` C1 learning pause/reset removed (stored reset date still honoured); `b54e2d9` C2 Effacer mon activité redone; `f821e5d` C3 delete all removed (pending file set aside); `c2db26c` C4 docs, Closes #344. Implementation R1 APPROVE at a232cdd (J1 low); main moved (e08d0ff, lab/ops removal by another session) → clean rebase, identical range-diff, targeted 231 passed, full suite no new failure, frontend 367 tests. J1 fixed in `ad495b6`.
- Full suite (Linux, no baseline): base 23a2cbf 46 failed (environment: model download 403, SQLite query plan, root user); push B 46 identical; push C after rebase 44 (two lab tests deleted on main), none new.
- Not testable here: real schtasks/registry, acceptance.ps1 (no PowerShell).
- Proposed follow-ups (not created): `clearLocalData` in feedbackOutbox.ts now unused; ADR 0034 and docs/design/learning-architecture-decisions.md still describe Pause/Reset learning (history); `purge_lab` backend parameter remains though the lab was removed (e08d0ff) — candidate for removal with lab_suspension; Linux known-failures baseline for compare_failures.
