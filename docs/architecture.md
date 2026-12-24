# Architecture

This document is the detailed, code-level companion to the README's architecture
overview. The README is the place to start; this file goes deeper on specific stages.
The reasons behind the durable decisions described here are recorded as ADRs in
[`docs/adr/`](adr/README.md).

## Pipeline Flow

```text
DISCOVERY / QUERY EXPANSION
    ↓
COLLECTION
    ↓
NORMALIZATION
    ↓
VALIDATION
    ↓
DEDUPLICATION
    ↓
HARD CONSTRAINT FILTERING
    ↓
REQUIREMENTS GATE  (education / experience / skill hard constraints)
    ↓
DETERMINISTIC SCORING
    ↓
STORAGE  (SQLite jobs.db — canonical job record + deterministic score)
    ↓
SEMANTIC MATCHING  (local sentence embeddings)
    ↓
OUTPUT  (Web UI dashboard / CLI)
```

The pipeline is implemented in `src/pipeline/orchestrator.py` and shared between the CLI
entry point (`src/main.py`) and the web API (`src/api/runner.py`). Business logic lives
in the orchestrator exactly once.

**Storage timing note**: the job's canonical record and deterministic score are
persisted to `jobs.db` immediately after scoring — *before* semantic matching
runs. That later stage operates on that run's in-memory job list and produces a per-run
ranking (final blended score, semantic score) recorded in the `job_scores` table; it does
not mutate the job's stored deterministic score.

## Removed: decision journal, review queue, active strategy

The decision journal (`src/decisions/`: one evidence record per job and run, rejected-job text
snapshots, the disagreement/abstention engine and the Review page), the one-shot orphan repair that
cleaned it, and the lab's active-strategy pointer were removed. Runs use `config/filters.yaml` and
`config/scoring.yaml`; the offer page explains the score from the job and its stored score.

The journal tables (`job_decisions`, `job_snapshots`, `strategy_versions`) are no longer written;
an older database loses them at start (see [Database](#database)). [ADR 0008](adr/0008-decision-journal.md) and
[ADR 0010](adr/0010-disagreement-and-abstention.md) are kept for history.

## Removed: feedback journal, outcome tracking, personalization

The feedback journal (`src/feedback/`, Save/Hide, answers, exposure log), outcome events
(`src/outcomes/`) and the personalization stage (`src/personalization/`) were removed. Their
tables (`feedback_events`, `exposure_log`, `outcome_events`, `job_feedback`) are no longer
written; an older database loses them at start (see [Database](#database)).
[ADR 0009](adr/0009-feedback-journal.md) is kept for history.

## Removed: evaluation harness

The offline evaluation harness (`src/evaluation/`: labelled datasets, runner, metrics, golden
files, real-data export and audit, held-out and pre-registered checks, the self-check and its
Start Menu shortcut) and `docs/lab/` were removed. The synthetic offer files under
`tests/fixtures/evaluation/datasets/` stay as test fixtures (`tests/dataset_fixture.py`).
[ADR 0007](adr/0007-evaluation-harness-outside-production-path.md) is kept for history.

## Order of the offers list

`GET /api/jobs` orders the visible run's offers by final score less an age penalty
(`src/pipeline/list_order.py`), when the list is read: recent offers come before equally good older
ones, and no stored score or tier changes ([ADR 0040](adr/0040-list-order-by-age.md)).

## Seen offers

`jobs.seen_at` is the time the user first opened an offer or gave it an application status; without
it the offer is new. The Offres page opens on **Nouveautés** when it holds something. Only the job
API and the page read it: no filter, score or order does ([ADR 0039](adr/0039-seen-offers.md)).

## Removed: Erase my activity

The in-app erasure (`src/privacy/`: Paramètres › Effacer mon activité, `/api/privacy/erase`, the
`/api/session` generation token and its `X-Erasure-Generation` header, the write lock while
erasing) was removed. Its `app_state` and `erasure_jobs` tables are dropped from an older database at start. An erasure
an older version left unfinished is set aside at start: its `ERASURE_PENDING` marker is renamed
`ERASURE_PENDING.abandoned` and one warning is logged. `src/storage/data_classes.py` still maps
where personal data lives. [ADR 0015](adr/0015-privacy-retention-and-erasure.md) is kept for history.

## Career Skill Graph

`src/skillgraph/graph.py` (`GET /api/skills/graph`, **Skills** page) is read-only analytics over the
stored jobs (opened with a `mode=ro` connection) and the profile's `target_skills`: technologies tagged
on jobs in a time window (restricted to the known-technology set of the IT preset —
`requirements.technologies` in `config/presets/it.yaml` — the requirements gate and `GET /api/jobs/stats` use), their demand among *relevant* jobs (latest final score ≥ 0.65, or acted on), co-occurrence edges, and gaps — unlisted skills ranked by relevant demand, each with its
evidence and the owned skills it co-occurs with. It never influences filtering, scoring or ranking,
and returns its limits with every response (tag coverage, target ≠ proficiency, rejected postings
not counted).

## Component Overview

| Stage | Module | Purpose |
|---|---|---|
| Discovery | `src/discovery/registry.py` | Loads and validates source configurations from `config/sources.yaml` |
| Query expansion | `src/discovery/query_expansion.py` | Generates multilingual search terms per source: the applicable preset's baseline (`config/presets/`) plus the profile's own terms, capped at `max_queries` (default 12) |
| Collection | `src/collectors/*.py` | Fetches raw jobs from each active source; never raises — returns a `CollectorResult` with `.errors` populated on failure |
| Normalization | `src/pipeline/normalize.py` | Maps source-specific data to the unified `Job` Pydantic model |
| Validation | `src/pipeline/validate.py` | Checks required fields and data integrity |
| Deduplication | `src/pipeline/deduplicate.py` | Intra- and cross-source deduplication via a deterministic identity hierarchy |
| Filtering | `src/pipeline/filter.py` | Ordered hard-constraint checks: location, remote, work_mode, seniority, published_age, salary, title_keywords, contract_type — first failure rejects the job |
| Requirements gate | `src/requirements/gate.py` (`HardConstraintGate`) | Hard/soft rejection on stated education, years of experience, and principal/mandatory skills vs. the profile. Failures are caught and treated as pass-through (recorded in `stats.requirements_gate_error`), never fatal |
| Scoring | `src/pipeline/scoring.py` | 5-factor weighted composite (location/domain/skills/seniority/experience) with domain and seniority hard gates, plus soft penalties carried over from the requirements gate and a language-mismatch penalty |
| Storage | `src/storage/sqlite.py` | Batch upsert into SQLite with an FTS5 full-text index; runs immediately after scoring |
| Semantic matching | `src/pipeline/semantic_matching.py` | Cosine similarity between job and profile embeddings (`paraphrase-multilingual-MiniLM-L12-v2`), with a persistent SQLite-backed cache |
| Web API | `src/api/app.py` | FastAPI application serving REST endpoints, background workers, and the built React frontend |

## Collectors

`src/collectors/registry.py` maps source type names to collector implementations. The
orchestrator loads collectors dynamically based on the `type` field in
`config/sources.yaml`. A shared retry/backoff/rate-limit layer lives in
`src/collectors/base.py` (`BaseCollector._fetch_with_retry`).

| Type | File | Status |
|---|---|---|
| `france_travail` | `france_travail.py` | Active — OAuth2 REST API, bounded concurrency, exhaustive pagination |
| `indeed` | `indeed.py` | Active — unofficial mobile GraphQL API, cursor-based pagination |
| `hellowork` | `hellowork.py` | Disabled in the registry — production HelloWork collection uses the separate scanner below |

The Bundesagentur, Arbetsförmedlingen, Greenhouse, Lever, SmartRecruiters, WorkingNomads and
remote/RSS collectors were removed (never turned on). A `sources.yaml` that still lists one is
skipped with a reason (`REMOVED_SOURCE_TYPES` in `src/collectors/registry.py`); offers they found
stay stored.

One source is collected by an independent scanner subsystem instead of through
this registry:

| Scanner | Module | Config | Notes |
|---|---|---|---|
| HelloWork | `src/hellowork/scanner.py` | — | Scanned after each user search, or once a day at sign-in (opt-in, ADR 0038), own staging DB |

Both bridge back into the main pipeline's job set via a `StagedSourceAdapter`.

## Deduplication Identity Hierarchy

**Intra-source** (same `source` value):

1. `(source, source_job_id)` — definite duplicate; the source guarantees uniqueness.
2. `(source, canonical_url)` — definite duplicate when `source_job_id` is absent.
3. Neither available — keep unconditionally; do not merge on title or company alone.

**Cross-source** (different `source` values):

1. Normalized `canonical_url` — globally unique identifier.
2. `(company_norm, title_norm, location_norm, employment_type)` — content identity,
   **only when company is non-empty**. Jobs from anonymous/unknown employers are never
   merged on content alone.

This prevents false deduplication of legitimate postings that share a title but differ
in location, city, or contract type.

## Requirements Gate

`src/requirements/gate.py`'s `HardConstraintGate` runs after hard filtering and before
scoring, and can reject a job regardless of how well it would otherwise score:

- **Education**: a level above `profile.max_education` that the posting *requires*
  (mandatory wording, or stated as the bar: "Bac+4 ou équivalent") → hard reject; a
  level only wished for ("souhaité", "apprécié", "un plus") → soft penalty (`education_preferred_penalty`, default 20%); explicitly
  non-eliminatory ("non éliminatoire", "not required") or unqualified mentions →
  nothing. See ADR 0004.
- **Experience**: mandatory years above the profile's max → hard reject; preferred
  excess → soft 20% penalty.
- **Principal skill in the title** not present in the profile → hard reject.
- **Mandatory skill in the description**: mandatory + principal → hard reject;
  mandatory + secondary → soft 40% penalty.

Individually toggleable via `profile.matching.education_hard_constraint`,
`principal_skill_gate`, and `mandatory_central_skill_gate`.

## Scoring Architecture (Phase 1/5)

`src/pipeline/scoring.py` computes a weighted composite from four factors, then applies
hard gates:

| Factor | Default weight |
|---|---|
| `location_fit` | 0.35 |
| `domain_relevance` | 0.25 |
| `skills_match` | 0.25 |
| `level_fit` | 0.15 |

`level_fit` ([ADR 0041](adr/0041-level-factor.md)) reads the title, then the years asked, then the wording
of the offer (`src/pipeline/level_wording.py`), which only ranks and never rejects.

- **Domain gate**: `domain_relevance ≤ 0.05` caps the composite at `domain_cap` (0.40).
- **Seniority gate**: `level_fit == 0.0` (a title above the target levels) multiplies the composite by
  `seniority_multiplier` (0.55).
- **Top of the scale**: after the gates, scores above 0.90 are compressed so that a perfect offer with the
  full location bonus (0.10) gets exactly 1.0 and the best offers do not tie.
- `score_to_tier()` classifies the final score into `exceptional` (≥84), `excellent`
  (≥75), `strong` (≥67), `relevant` (≥60), or `low_priority`. This is the single
  canonical implementation; other consumers import it, except
  `frontend/src/utils/scoreToTier.ts`, a documented manual mirror kept in sync by hand.

## Embedding Layer (Phase 3)

`src/embeddings/embedding.py` runs the model's pinned ONNX export with ONNX Runtime
(`src/embeddings/onnx_encoder.py`, no PyTorch; in-memory LRU-ish cache,
SHA-256 keyed). The default model is `paraphrase-multilingual-MiniLM-L12-v2`
(384-dimensional, multilingual, CPU-ready, ~470 MB on first download). The *durable*
cache lives in `Storage` (SQLite `job_embeddings` table, keyed by job id + model name +
content hash), managed by `src/pipeline/semantic_matching.py`, not by `EmbeddingService`
itself.

The semantic matching stage:
1. Builds/reuses a cached profile embedding (`build_profile_embedding`), keyed by
   profile content hash + model name.
2. Computes cosine similarity between each job and the profile embedding.
3. Rescales the raw similarity against a fixed floor/ceiling
   (`similarity.reference_floor`/`reference_ceiling` in `config/semantic_config.yaml`),
   zeroing scores below `similarity.min_threshold` (0.3).
4. Blends: `final = (1 − w) × deterministic + w × semantic_normalized`, where `w` is
   `similarity.weight` — shipped at **0.06** (tuned down from a 0.2 code default after a
   benchmark found weak correlation with domain relevance).

## Caching Strategy

| Cache | Key | Invalidation |
|---|---|---|
| Job embedding | job content hash + model name | Content or model change |
| Profile embedding | profile YAML hash + model name | Profile or model change |

## Web API and Frontend

`src/api/app.py` is a FastAPI application that, at startup:

- Initializes/recovers the job and run databases (including stale "running" row
  recovery via PID + heartbeat).
- Seeds the bundled ESCO dataset if the ESCO database is empty.
- Starts the scheduler service (dispatch on request: it records searches, chains the HelloWork scan
  after each one, and starts the day's scan when the tray asks for it, ADR 0037 and 0038).
- Exposes REST endpoints under `/api/` for jobs, pipeline control, profile, dashboard,
  ESCO, departments, the HelloWork scanner, and the scheduler.
- Serves the built React frontend as a SPA from `frontend/dist/` in production, if
  present.

`src/api/runner.py` runs the pipeline on a background daemon thread (one run at a time),
writing progress to the run's database row and mirroring it over Server-Sent Events for
the dashboard — there is no websocket and no separate polling loop in the runner itself.

The React frontend (`frontend/`) is built with Vite, TypeScript, and React Query;
styling uses plain CSS custom properties, not a CSS framework.

## Database

A single SQLite database, `data/jobs.db` (WAL mode, `synchronous=NORMAL`,
`busy_timeout=5000ms`), holds jobs (+ FTS5 index), pipeline run history, per-run job
scores, rejection records, source checkpoints, embedding caches, schedules and the HelloWork staging tables.
The tables of removed features (feedback, outcomes, personalization, erasure, the decision journal, the
local AI, LinkedIn, self-monitoring, the Quality page; `REMOVED_FEATURE_TABLES` in
`src/storage/migrations.py`) are dropped from an older database by the data migration
`drop_removed_feature_tables`, after the copy to `data/backups/` every data migration of a database over
200 MB gets (without room for it, the migration waits for a later start). The space they leave inside
the file returns to the disk with a compaction: Paramètres › Données offers "Compacter la base" when
no expired offer is old enough to remove. `data/esco.db` holds
the ESCO taxonomy separately. There is no versioned migration framework: schema
evolution uses idempotent `ALTER TABLE ADD COLUMN` checks plus a small ledger of
one-time named data migrations already applied.

## Configuration

All user-tunable parameters live in `config/`. For `profile.yaml`, a
gitignored `profile.local.yaml` sibling replaces the tracked
default when present; readers resolve it at call time and the application writes only
the local file (`src/config_files.py`).

| File | Purpose |
|---|---|
| `config/profile.yaml` | Candidate profile: target domains, skills, geography, contract types, seniority/experience bounds, languages, requirements-gate toggles |
| `config/sources.yaml` | Job sources: name, type, URL, active flag, per-source settings |
| `config/filters.yaml` | Hard constraints: domain/contract keywords, seniority exclusions, title exclusions, remote scope |
| `config/scoring.yaml` | Score weights and gate thresholds; the age penalty of the list order (`list_order`) |
| `config/semantic_config.yaml` | Embedding model, similarity weight/threshold, normalization anchors |
| `config/schedules.yaml` | The two manual schedules (search, HelloWork scan) that record executions |
| `config/retention.yaml` | Pipeline-run history retention policy |
