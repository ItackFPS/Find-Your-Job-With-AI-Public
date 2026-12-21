# The evaluation harness lives outside the production path and replays the real functions

**Status: abandoned (2026-12-21).** The evaluation harness was removed on 2026-12-08 (19932b2). Kept for history; the code it cites no longer exists.

`src/evaluation/` measures the pipeline offline: versioned datasets (JSONL + hashed
manifest), a decision-level runner, metrics, immutable run results and "golden"
decisions. It calls the production functions (`filter_jobs`, `RequirementExtractor`,
`gate_jobs`, later `score_jobs_with_breakdown`) instead of re-implementing them, and
`tests/test_evaluation_isolation.py` fails if any other `src/` module imports it.
Ground-truth labels are joined only after inference; results never touch `jobs.db`;
no network or LLM is needed (an LLM is opt-in per run).

We chose this because evolving the matching safely requires measuring it first, and a
harness that shared code paths with production could not detect production changes (or
could itself change production). Time-dependent checks are frozen to the dataset's
`as_of` so replays are reproducible.

## Consequences

- The golden file is a **change detector, not a quality target**: a diff means "a
  decision changed — review it". It must never be tuned against, and sets no
  precision/recall floor (consistent with `tests/test_ai_filter_benchmark_50.py`).
  The only hard gate is the safety invariant `unsafe_rejection_rate = 0` on jobs
  labelled `accept`, enforced by `tests/test_hard_filter_benchmark.py` on its corpus.
- Real-job datasets exported from `jobs.db` contain only jobs accepted at the time
  (rejected jobs keep no description). They therefore expose false positives but cannot
  measure false negatives; runs on them carry an explicit survival-bias warning.
- Labels are split once, by a hash of the dataset id and job id (`src/evaluation/heldout.py`): 30 %
  are **held out** and judge only changes pre-registered beforehand (`docs/lab/preregistered/`); the
  rest is the **tuning** part. The lab's `run`, `agent` and `approve` use the tuning part of a real
  dataset unless told otherwise, the agent can never use the held-out part, and a restricted run is
  recorded as `<dataset_id>@<split>`. Every run states its split (`metrics.split`).
- Exports are stratified with unequal selection probabilities. `run --sampling` reports the
  uniform cohorts (`random_control` over stored jobs, `pipeline_rejected` over rejected ones) beside the
  pooled metrics. It reads only the strata and pool sizes from the private sidecar, and outputs aggregates.
- Hard filters and gates only reject; location and the other preferences rank (ADR 0005; location
  rejects only beyond `max_distance_km` when the profile sets `strict_distance`). A
  job labelled `reject` "for location" therefore usually passes and counts as a false positive in the
  confusion metrics. Runs also report `ranking` (AUC and precision@k of the deterministic score
  over the accepted jobs, and what the `relevant` tier floor shows). This is the measure for
  scoring changes. Offline it is a proxy, because production blends in semantic similarity.
- The runner mirrors the orchestrator's requirements-gate wiring and builds the scoring
  config through the shared `scoring.build_scoring_config`.
  `tests/test_evaluation_orchestrator_equivalence.py` runs the real `run_pipeline()` on
  the same jobs and requires identical accepted sets, scores and factors, so drift fails
  a test. A future refactor could still extract the gate wiring.
- ESCO synonym enrichment is off by default in evaluation runs (results must not depend
  on a developer's `data/esco.db`); `--esco-db` enables the production lookup and joins
  the strategy fingerprint.
- `self-check` (2026-10) reuses the golden file as the **recorded baseline** instead of adding a
  second baseline store: it classifies each verdict that moved since the baseline as fixed, broken or
  unjudged, and reports `regression` only for broken labelled jobs. Refreshing the golden file is
  still a reviewed change. The status is not a quality verdict either. It says the benchmark did not
  move the wrong way, and it reports ranking as "not measured" because these labels say "eligible
  or not", not "how relevant".
