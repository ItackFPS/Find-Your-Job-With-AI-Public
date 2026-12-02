# Issue #260 follow-up plan (Q2): skip the retention backup copy when nothing is older than the bound

## Problem statement

PR #332 (squash `feb4c1b`) lowered `record_retention_days` from 365 to 90. It also made the first purge at a
retention bound copy `jobs.db` to `data/backups/jobs-journal-retention-<N>d-<time>.db` once, and record that
in `db_migrations` (owner decision #260 Q1). The copy is skipped only *while* no row is older than the bound.
No marker is written in that case. So a fresh install (or one whose journal is younger than 90 days) still
gets the full-size, permanent copy on the first day a row passes 90 days. By then `jobs.db` holds about
90 days of journal (projected ~4.5 GB), and that copy protects no row that the old 365-day promise covered.

Owner decision #260 Q2 (2026-12-02, "Only when needed"): "Copy only if the database actually has rows older
than 90 days (kept under the old 365-day promise). Fresh installs just record the marker, no multi-GB copy."

## Evidence (commands + output)

Worktree at `origin/main` (`8ccd1ec`), which contains `feb4c1b`. Python resolves to the worktree:

```
$ cd <worktree> && <venv>/bin/python -c "import src;print(src.__file__)"
<worktree>/src/__init__.py
```

Reproduction script (scratchpad `q2/repro_q2.py`, run with the worktree as cwd). It sets up a temp DB, writes
a 10-day-old decision, and calls `backup_before_record_purge(90)`. It then writes a 91-day-old decision and
calls it again:

```
$ <venv>/bin/python <scratchpad>/q2/repro_q2.py
run 1 (no old rows): True
  markers: []
run 2 (one row aged past 90 d): True
  copies: [['jobs', 'journal', 'retention', '90d']]
```

Run 1 records no marker, so run 2 makes the full copy, even though no row from before the bound existed
when 90 days first applied.

Baseline: `python -m pytest tests/test_decision_journal_storage.py -q` gives `20 passed`.

## Root cause

`src/decisions/storage.py:478-480` (`DecisionStorage.backup_before_record_purge`):

```python
cutoff = ...
if not conn.execute("SELECT 1 FROM job_decisions WHERE decided_at < ? LIMIT 1", (cutoff,)).fetchone():
    return True                                            # nothing to delete yet: no copy
```

The "nothing to delete" branch returns without inserting the marker
`decision-journal-retention-backup-<N>d`. The marker is only written after a successful `backup_database`
(lines 481-485). So the copy is deferred, not avoided.

The only caller is `src/decisions/recorder.py:353` (`DecisionRecorder.finalize`). It runs after `write_run`
and `purge_text`, and calls `purge_records` only when the method returns True. No other code reads the
marker. `src/storage/migrations.py:75-78,173` only checks its own migration names against `db_migrations`,
so an extra row there is ignored, as the Q1 marker already shows. `src/storage/data_classes.py:47`
classifies the table as "control".

## Classification & severity

Feature-level behaviour change inside an existing fix (owner-requested follow-up to the #260 bug fix).

- Severity: low to medium. It costs disk (one permanent multi-GB file per fresh install) and loses no data.
- Complexity: trivial (about 3 changed lines of code, plus docs).
- Regression risk: low. One function and one caller, both already covered by tests.

## Proposed solution

In `backup_before_record_purge`, when the marker is absent and no `job_decisions` row is older than the
bound, insert the marker (`INSERT OR IGNORE`, in its own transaction) and return True. After that, later
purges at this bound need no copy.

When rows older than the bound exist, keep the current behaviour unchanged: copy, then write the marker, then
purge. If the copy fails, return False, keep the rows, and retry next run. Bound `<= 0` stays a no-op (no
marker). A lower bound later still gets its own check, using the same rule.

Update the docstring and the two user-facing descriptions (`docs/architecture.md`, the
`config/decisions.yaml` comment) so they say the copy is only made when rows older than the bound exist at
the first run with that value.

## Files/components affected

- `src/decisions/storage.py`: `DecisionStorage.backup_before_record_purge` (code and docstring).
- `tests/test_decision_journal_storage.py`: storage and recorder tests for the backup gate.
- `docs/architecture.md`: the paragraph at lines 84-89 ("The first purge at a retention value ...").
- `config/decisions.yaml`: comment at lines 19-20 (no value change).
- `src/decisions/recorder.py`: no change. Its comment at lines 351-352 stays accurate ("the first purge at a
  retention bound backs jobs.db up once"). One clause may be added to it, but that is not required.

## Required changes

1. `storage.py`, the nothing-to-delete branch:
   ```python
   if not conn.execute("SELECT 1 FROM job_decisions WHERE decided_at < ? LIMIT 1", (cutoff,)).fetchone():
       with conn:                                   # nothing older than the bound: no copy needed, ever (#260 Q2)
           conn.execute("INSERT OR IGNORE INTO db_migrations (name) VALUES (?)", (marker,))
       return True
   ```
   Optionally factor the two identical marker inserts into one local helper. Keep it minimal.
2. Docstring: say that the bound is recorded without a copy when no row is older than it at the first check
   (fresh installs), and that the copy is made only when such rows exist.
3. `docs/architecture.md`: "The first purge at a retention value copies ... once before deleting anything"
   becomes "the first run with a retention value copies `jobs.db` ... once before deleting anything, if it
   holds decision rows older than that value (for example the first run after upgrading from 365 to 90 on an
   install with more than 90 days of journal). Otherwise (a fresh install, or a journal younger than the
   bound) the bound is only recorded and no copy is made." Keep the rest of the paragraph (retry, permanence,
   Settings › Data, batches).
4. `config/decisions.yaml` comment: "The first purge at a new value copies jobs.db ..." becomes "The first run
   at a new value copies jobs.db to data/backups/ once before deleting anything, but only if older rows
   exist; that full-size copy ...".

## Tests to add or modify

In `tests/test_decision_journal_storage.py`:

- **New `test_a_bound_first_seen_with_nothing_older_is_recorded_without_a_copy`** (fails before the fix).
  - Write a 10-day-old record and call `backup_before_record_purge(90)`. Assert it returns True, that no
    `backups/` copy exists, and that the `decision-journal-retention-backup-90d` row exists in
    `db_migrations`.
  - Then write a 91-day-old record and call it again. Assert it returns True and that there is still no
    `jobs-journal-retention-90d-*.db`.
  - Then `purge_records(90) == (1, 0)`: the aged row is purged without a copy.
  - Before the fix, the marker assertion fails and the second call creates a copy.
- **Modify `test_the_first_purge_at_a_bound_backs_the_database_up_once`.** Its opening line currently
  asserts "nothing old: no copy" on an empty DB and then expects a copy for a 200-day row added later. Under
  Q2 that sequence correctly yields no copy, so this test fails after the fix. Change it as follows:
  - Drop the empty-DB pre-call. Write the 200-day row first, then expect exactly one copy that contains the
    row. Keep the "once per bound" assertions.
  - Make the lower-bound step (30 d) explicit: a row older than 30 days exists (the 95-day `old2` row), so
    the 30-day bound gets its own copy. This is unchanged.
  - Add: a further bound (for example 10 d) whose first check finds nothing older records its marker without
    a copy.

  This edit follows the owner-decided behaviour change. It does not weaken the test: the copy-when-old-rows-
  exist path is still asserted.
- **Unchanged, must still pass:**
  - `test_no_purge_when_the_backup_cannot_be_made` (old rows plus a failed copy: False, then retried).
  - `test_finalize_purges_old_records_only_after_a_backup[False|True]` (91-day row: the copy-gated purge at
    the call site).
  - `test_default_record_retention_is_90_days_and_purges_at_that_bound`.
- **Optional new call-site test, `test_finalize_on_a_fresh_journal_records_the_bound_without_a_copy`.**
  - Run a real `DecisionRecorder.finalize` on a temp DB with only recent rows. Assert the marker exists and
    `backups/` is absent.
  - Then insert a 91-day row and finalize again. Assert the row is purged and there is still no copy.

Commands: `python -m pytest tests/test_decision_journal_storage.py -q` (targeted), then
`python -m pytest -m "not network" -q`, because the change touches `db_migrations`, a shared control table.

## Migration / compatibility

- No schema, config-schema, API or default change. Only the timing of an existing `db_migrations` marker
  row changes.
- Installs already upgraded with the copy made: the marker already exists, so nothing changes.
- Installs on `feb4c1b` whose journal is still younger than 90 days: the next run records the marker, and
  they never get the copy. This is the intended Q2 behaviour.
- Installs upgrading from 365 with rows older than 90 days: unchanged (copy, then purge).
- `record_retention_days: 0`: unchanged (no marker, no copy, no purge).

## Regression risks

- **A journal that is under 90 days old at upgrade time** (for example 60 days of history kept under the
  365-day promise). The first run at 90 finds nothing older than 90 days and records the marker. From day 91
  the oldest rows are purged without a copy. This is the literal owner rule ("copy only if the database
  actually has rows older than 90 days") and it is what this plan implements. It is noted here so the
  reviewer sees it. Q2's alternative ("always copy") was rejected by the owner.
- **The marker is written on the first finalize after this change,** including on an empty journal (a brand
  new install). It is harmless: `INSERT OR IGNORE`, and no reader except this method.
- **Concurrency:** the same as the existing marker write (`INSERT OR IGNORE`, busy_timeout). Two concurrent
  finalizes cannot both copy: in the nothing-older case, neither copies.
- **Clock moved backwards or rows with future `decided_at`:** these only make "nothing older" more likely,
  and the effect is the same as on a fresh install. Acceptable.

## Acceptance criteria

1. On a DB with no `job_decisions` row older than the bound, the first `backup_before_record_purge(N)`
   (N > 0) records `decision-journal-retention-backup-<N>d` and makes no copy. Later calls after rows age
   past N make no copy and return True, and `purge_records` deletes those rows.
2. On a DB with rows older than N at the first check: exactly one `jobs-journal-retention-<N>d-*.db` copy is
   made before any purge, holding those rows. If the copy fails, the call returns False, the rows are kept,
   and the call is retried next run. This is unchanged from Q1.
3. N <= 0: no marker, no copy, no purge (unchanged).
4. The docstring, `docs/architecture.md` and the `config/decisions.yaml` comment describe the conditional
   copy.
5. `tests/test_decision_journal_storage.py` and `python -m pytest -m "not network" -q` pass, except the 2
   known local-CRLF v1-fixture hash tests on Windows checkouts.

## Owner decisions needed

None. Q1 and Q2 are confirmed. The behaviour for a journal under 90 days old at upgrade time (see Regression
risks) follows the literal Q2 wording. It is flagged for the reviewer, not as a blocking question.

## Out of scope / follow-ups

- Residual risks already recorded for #332 (a long-lived reader growing the WAL during the purge; the
  orphan-snapshot sweep cost at real scale; the backup helper rotating `jobs-upgrade-*`). These are not
  touched here.
- Any automatic deletion or rotation of existing `jobs-journal-retention-*` copies. They stay permanent and
  are deleted by hand, as already documented.
- `ISSUE_REGISTRY.md`, `ISSUE_DECISIONS.md` and `AUTOMATION_LOG.md` are updated by the orchestrator.

## Owner answers (chat, 2026-12-02)

- Q2: "Only when needed" — copy only if the database has journal rows older than 90 days.
- Q2 follow-up (upgrade from 365 days with a journal younger than 90 days): "No copy".

## Red Team verdict — round 1 (plan)

VERDICT: APPROVE · MODE: plan · REVIEWED_SHA: 8ccd1ec6eebfcb4ec9ea5e3d3e61bcd1797a22f4

Independent restatement: `backup_before_record_purge` returns True without recording the
per-bound marker when nothing is older than the bound, so the copy is only deferred; every fresh
install (and every upgraded install with a journal younger than 90 days) later gets a permanent
full-size copy. Root cause confirmed at `src/decisions/storage.py:478-479` (marker only written
at 484-485 after a backup); only caller `src/decisions/recorder.py:353-356`; no other reader of
the marker (`git grep`); `pending_data_migrations` ignores foreign names
(`src/storage/migrations.py:74-78`); `tests/test_decision_journal_storage.py` 20 passed at base,
encoding the deferred-copy behaviour (143-147). Checklist 1–14 all answered with evidence; no
contract change; no required changes.

Notes for the implementer: (1) in the modified test, a 10-day second bound would still see the
95-day row and copy — purge first or use a bound above 95 days (e.g. 120); (2) keep an explicit
"nothing old: no copy, marker present" assertion; (3) run the full `-m "not network"` suite
(shared control table `db_migrations`).

Tried and did not break: other readers / set-equality on `db_migrations`; leftover docs promising
a copy (only `docs/architecture.md:84-89` and `config/decisions.yaml:19-20`, both in the plan);
concurrency/idempotency (`INSERT OR IGNORE`); upgrade with rows older than 90 days still copies
before any delete and a failed copy still blocks the purge.

Residual risk (not blocking): toggling 90d → 0 (keep forever) → 90d purges long-kept rows with
no copy; Q1 already behaved so after its copy, Q2 extends it to installs that never copied.
