# Issue #275 plan: fix flaky `test_use_ai_recorded_in_run_stats_immediately`

- Branch: `fix/275-flaky-run-stats-ai-flag` (from `origin/main` 5c219b2)
- Mode: plan (nothing implemented, nothing committed)

## Problem statement

`tests/test_api_pipeline.py::TestStartRunAIFlag::test_use_ai_recorded_in_run_stats_immediately`
fails intermittently with `AssertionError: assert False is True` on
`row["stats"].get("use_ai")`. It is supposed to check that `PipelineRunner.start_run` writes
`{"use_ai": true}` to the run row before the pipeline starts, so the dashboard can show it from
the first poll. The test currently passes or fails depending on thread timing.

## Evidence (commands + output)

All commands were run from the worktree with `D:/fyjc/Scripts/python.exe`.
`python -c "import src;print(src.__file__)"` printed the worktree's `src\__init__.py`.

1. A single run fails on the first try:

   ```
   python -m pytest "tests/test_api_pipeline.py::TestStartRunAIFlag::test_use_ai_recorded_in_run_stats_immediately" -q -p no:cacheprovider --durations=5
   E       AssertionError: assert False is True
   E        +    where ... = {'collected': 0, 'validated': 0, 'deduplicated': 0, 'filtered': 0, ...}.get
   1.40s setup / 0.47s call
   1 failed in 21.50s
   ```

   The stats dict in the failure is a full `PipelineStats().to_dict()` with no `current_stage` key.
   That is the payload `complete_run` writes at the end of `_execute`. It is not the
   `{"use_ai": True}` that `start_run` writes, and not a progress-callback payload.

2. 50 repetitions of the unmodified test in one process fail 16 times (32 %).
   `pytest-repeat` is not installed, so a stand-in plugin in the scratchpad parametrizes the test
   N times (`repeat_plugin.py`, 15 lines, not committed):

   ```
   REPEAT=50 PYTHONPATH=<scratchpad>/repro275 python -m pytest "tests/test_api_pipeline.py::TestStartRunAIFlag::test_use_ai_recorded_in_run_stats_immediately" -q -p no:cacheprovider -p repeat_plugin
   16 failed, 34 passed in 87.05s
   ```

3. A slower test-side read makes the failure deterministic. `slow_reader_plugin.py` adds 0.3 s to
   `RunStorage.get_run`, on the main thread only:

   ```
   REPEAT=5 ... -p repeat_plugin -p slow_reader_plugin   ->  5 failed
   ```

4. Prototype of the proposed fix: a scratch copy of the test with the gate described below, using
   the same fixtures and loading `tests.conftest` as a plugin:

   ```
   REPEAT=50 ... python -m pytest <scratchpad>/repro275/test_proto_gated.py --rootdir=. -p tests.conftest -p repeat_plugin
   50 passed in 105.33s
   REPEAT=20 ... same + -p slow_reader_plugin
   20 passed in 39.79s
   ```

5. Mutation check: the fixed test still catches the regression it is meant to catch.
   `no_prepopulate_plugin.py` turns `RunStorage.update_run_stats` into a no-op, which simulates
   `start_run` no longer pre-populating `use_ai`:

   ```
   REPEAT=3 ... test_proto_gated.py ... -p no_prepopulate_plugin
   E       AssertionError: assert None is True
   3 failed
   ```

6. No existing fix: `git log origin/main -S test_use_ai_recorded_in_run_stats_immediately` shows
   only the initial public import. None of the open PRs (#327 to #332, #334) touch
   `tests/test_api_pipeline.py` or `src/api/runner.py`.

## Root cause

This is a race between the test's read and the runner thread's final write. The bug is in the
test, not in the product.

- `src/api/runner.py:117-125` (`start_run`): runs `create_run`, then
  `update_run_stats(run_id, {"use_ai": use_ai})`, then `commit`. All of this happens
  synchronously, before the thread starts (`runner.py:133-139`).
- `src/api/runner.py:180-227` (`_execute`, background thread): calls `run_pipeline(...)` and then
  `rs.complete_run(run_id, result.stats.to_dict())`. `complete_run` (`src/storage/runs.py:234-248`)
  **replaces** `stats_json`.
- The test's fake (`tests/test_api_pipeline.py:214-228`) does `time.sleep(0.05)` and returns
  `PipelineStats()`. Its `use_ai` defaults to `False` (`src/pipeline/orchestrator.py:120`).
- The test reads the row after `client.post(...)` returns (`tests/test_api_pipeline.py:231-238`).
  To win, the main thread must get through several steps within the remaining 50 ms (less the
  thread's HelloWork snapshot):
  - the rest of the sync route handler (`src/api/routes/pipeline.py:84-91`)
  - response serialization and the TestClient/anyio portal round trip
  - `r.json()`
  - a new SQLite connection with 3 PRAGMAs, then the `SELECT`

  It does all this while competing for the GIL with the runner thread. On this machine it loses
  about one time in three. When it loses, `complete_run` has already replaced
  `{"use_ai": true}` with the fake's stats (`use_ai: false`).

The product behaves correctly. The real `run_pipeline` sets `stats.use_ai = use_ai` at
`orchestrator.py:287-288`, and `to_dict()` includes it (`orchestrator.py:217`). So in production
the final stats carry the same value. Only the fake's default `False` overwrites it.

## Classification & severity

- Classification: bug (test-only flakiness / race in the test).
- Severity: P3, low. The noise is in CI and local runs only, with no user impact.
- Complexity: trivial. One test function changes and no production code changes.
- Regression risk: very low.

## Proposed solution

Replace the 0.05 s sleep with explicit synchronization. The fake pipeline blocks on a
`threading.Event` until the test has read the row:

- `release = threading.Event()`. In the fake, call `release.wait(timeout=5.0)` instead of
  `time.sleep(0.05)`. The timeout is only a safety net so a broken test cannot hang the suite. It
  matches the existing 5 s deadline in `_wait_for_run`.
- In the test, put the POST and the row read in `try:` and call `release.set()` in `finally:`.
  Then call `self._wait_for_run(client)`, still inside the `patch(...)` block, so the thread never
  reaches the real `run_pipeline`.
- The assertions stay unchanged: `row is not None` and `row["stats"].get("use_ai") is True`.

Why this is deterministic: while the fake is blocked, `_execute` cannot reach `complete_run` or
`fail_run`. The fake never calls `progress_callback`. The HelloWork staged-source snapshot does not
touch `pipeline_runs`. The only write to `stats_json` that happens before the read is the one
`start_run` committed before it started the thread and before the HTTP response. This holds
however slow either thread is. Evidence items 3 and 4 show this.

Test-only alternatives that were rejected:

- A longer sleep: still a race, and the issue forbids sleeps.
- Making the fake return `stats.use_ai = True`: the test would then pass even if `start_run`
  stopped pre-populating, because `complete_run` would write `True`. That weakens what the test
  proves. It is also the opposite of the "immediately" intent.
- Polling for the value: a weaker assertion that could pass from the final write.

## Files/components affected

- `tests/test_api_pipeline.py`: `TestStartRunAIFlag.test_use_ai_recorded_in_run_stats_immediately`
  only, plus `import threading` at the top of the module.
- No change under `src/`.

## Required changes

1. `tests/test_api_pipeline.py`: add `import threading` with the other stdlib imports.
2. In `test_use_ai_recorded_in_run_stats_immediately`:
   - Create `release = threading.Event()`.
   - In the fake, replace `time.sleep(0.05)` with `release.wait(timeout=5.0)`, and update the
     comment to "Hold the run open until the test has read the row, so complete_run cannot
     overwrite the pre-populated stats first".
   - Put the POST and the read in `try/finally: release.set()`, then call `_wait_for_run`.
   - Keep the docstring and both assertions as they are.
3. One commit:
   `test(api): sync the use_ai run-stats test on an event, not a sleep`.
   Body: the root cause in two lines and `Closes #275`. Include this plan file.

## Tests to add or modify (names + what they assert, which fail before the fix)

- Modified: `TestStartRunAIFlag::test_use_ai_recorded_in_run_stats_immediately`. It still asserts
  that the run row's `stats.use_ai is True` right after `POST /api/pipeline/run {"use_ai": true}`
  returns, before the pipeline completes.
  - Before the fix it fails intermittently: 16/50 in-process, and 5/5 with a 0.3 s slower read.
  - After the fix (prototype) it passes 50/50, and 20/20 with the slowed read.
  - It still fails (3/3) if `start_run` stops pre-populating `use_ai` (mutation check). So it is
    not weakened.
- No new test. The flake is the bug, and the 50-run check below is its regression proof.

Verification at implementation time:

1. Targeted, once:
   `python -m pytest "tests/test_api_pipeline.py::TestStartRunAIFlag::test_use_ai_recorded_in_run_stats_immediately" -q`
2. **50 consecutive passes** in one process, using the same stand-in repeat plugin as the
   baseline. It lives in the scratchpad and is not committed, because CLAUDE.md §10 rules out
   adding a dependency such as `pytest-repeat` for a one-off check:
   `REPEAT=50 PYTHONPATH=<scratchpad>/repro275 python -m pytest "tests/test_api_pipeline.py::TestStartRunAIFlag::test_use_ai_recorded_in_run_stats_immediately" -q -p no:cacheprovider -p repeat_plugin`
   Expected: `50 passed`. Baseline on main: `16 failed, 34 passed`.
3. Stress, deterministic reproduction of the old failure:
   the same command with `REPEAT=20 ... -p slow_reader_plugin`. Expected: `20 passed`.
   Before the fix: all fail.
4. Cross-check in fresh processes, 10 separate interpreter runs (about 20 s each):
   `for i in $(seq 10); do python -m pytest "<test id>" -q -p no:cacheprovider || break; done`.
   All must pass.
5. The whole file: `python -m pytest tests/test_api_pipeline.py -q`. Run it in the background with
   a long timeout, because the file is slow here.
6. Suite: `python -m pytest -m "not network" -q`, since CI runs this. Advisory:
   `ruff check tests/test_api_pipeline.py`, reporting new findings on touched lines only.

The scratch plugins are in
`C:\Users\angel\AppData\Local\Temp\claude\735c243555c35ff3\4c44eeb7-efa9-4128-a7cd-6cc10e6112ea\scratchpad\repro275\`.
If the scratchpad has been cleared, recreate `repeat_plugin.py`. It is a `_repeat_idx` indirect
fixture plus a `pytest_generate_tests` that parametrizes it over `range(int(os.environ["REPEAT"]))`.
Recreate `slow_reader_plugin.py` the same way: an autouse fixture that adds `time.sleep(0.3)` to
`RunStorage.get_run` when called on the main thread.

## Migration / compatibility

None. The change is test-only, with no contract, schema, config or API change.

## Regression risks

- If the runner thread somehow never reaches the fake, `release.set()` is harmless and
  `_wait_for_run` returns at once.
- If the test body raises before the read, `finally` still releases the thread, so no daemon
  thread is left blocked. The 5 s `wait` timeout bounds the worst case either way.
- `_wait_for_run` stays inside the `patch` block, so the thread cannot reach the real
  `run_pipeline` after the patch ends. This keeps the guarantee documented at
  `tests/test_api_pipeline.py:55-57`.

## Acceptance criteria

- [ ] Root cause identified: the race between the test's read and `complete_run` in the runner
      thread, with the fake's default `use_ai=False`. Documented above with evidence.
- [ ] Fixed without sleeps or weakened assertions: the `time.sleep(0.05)` is replaced by an Event
      gate, the assertions are unchanged, and the mutation check still fails.
- [ ] 50 consecutive passes (verification step 2), plus the slowed-read stress run (step 3) and
      10 fresh-process runs (step 4).
- [ ] `tests/test_api_pipeline.py` and `-m "not network"` are green, or any unrelated failures are
      reported with evidence.

## Owner decisions needed

None.

## Out of scope / follow-ups

Proposed issues, not to be fixed here:

- The `client` fixture in `tests/test_api_pipeline.py:19-38` has two problems:
  - It builds `PipelineRunner(db_path=tmp_db)` with the default `config_dir="config"`, so the
    runner reads the real `config/` directory. This is read-only, but it is not isolated.
  - It sets `app.state.db_path` and `app.state.runner` directly, without `monkeypatch.setitem`.
    The values leak into later tests. `tests/conftest.py:205-233` (`isolated_app`) shows the
    isolated pattern.
- Several other tests use a fixed `time.sleep(...)` to order thread events, for example
  `tests/test_scheduler_service.py` (0.5 to 0.8 s waits) and `tests/test_crash_resume.py:93,144`.
  They may be latent flakes of the same class and are worth one audit issue. None is reported as
  failing in #275.

## Red Team verdict — round 1 (plan)

VERDICT: APPROVE · MODE: plan · REVIEWED_SHA: 5c219b2bd40d5416d1d5057d0267dc96aad79086 (2026-12-01)

Process note: the reviewer disclosed it opened the plan in the same first step as its
instructions, before its own investigation (its instructions say investigate first); it states
everything was re-derived from code and its own runs.

Evidence it recorded (own harness under the session scratchpad, independent of the plan's plugins):

- Writers of `pipeline_runs.stats_json`: `src/api/runner.py:124, 172, 223, 227, 256` only; all
  replace (`src/storage/runs.py:226-261`). Real `run_pipeline` sets `stats.use_ai`
  (`src/pipeline/orchestrator.py:288`) → test-only defect.
- Baseline x30: 12 failed / 18 passed. Baseline with main-thread read slowed 0.3 s: 5/5 failed.
- Event-gated prototype x50: 50 passed; with read slowed 1.0 s x10: 10 passed (runner not left
  running); with `use_ai` dropped from `update_run_stats` x3: 3 failed (`assert None is True`).
- No open PR touches `tests/test_api_pipeline.py`, `src/api/runner.py`, `src/storage/runs.py`.
- Alternatives rejected: setting `use_ai=True` in the fake (weakens the test); asserting inside
  the fake (checks a different moment than the docstring promises).
- Required changes: none. Optional nit: `release.wait(timeout=5.0)` could be 30 s at no cost on
  the happy path (removes a theoretical false failure on a very slow runner).
- Not verified at plan stage: whole file, `-m "not network"`, 10 fresh-process runs.
