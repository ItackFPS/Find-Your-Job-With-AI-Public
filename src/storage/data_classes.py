"""Where personal data lives: every SQLite table the application creates, classified (ADR 0015).

The in-app privacy action that used this registry ("Erase my activity") was removed; the
registry stays as the map of where personal data lives, and ``tests/test_data_classification.py``
fails on any table created in ``src/`` that is not listed here. Adding a table therefore means
classifying it.

Classes (ADR 0014 planes, ADR 0015):

* ``personal``    — what the user did or said (plane P).
* ``derived``     — computed from personal data (plane P).
* ``control``     — migrations and application state; counts and opaque ids only.
* ``public``      — collected offers and what the engine computed from them (planes E, M).
* ``operational`` — runs, schedules, sources, jobs of the application itself (plane O).

A table of class ``public`` or ``operational`` may still hold personal **columns** (the application
tracker in ``jobs.application_status``, a user stance copied into a decision). They are listed in
``PERSONAL_COLUMNS``.
"""

from __future__ import annotations

from typing import Literal

DataClass = Literal["personal", "derived", "control", "public", "operational"]

# Tables of jobs.db (the application database).
JOBS_DB_TABLES: dict[str, DataClass] = {
    # -- personal: the user's own actions and answers
    # Tables of removed features are no longer written, and the data migration
    # ``drop_removed_feature_tables`` (src/storage/migrations.py) drops them from an older database.
    # Left by the removed feedback, outcome and personalization features.
    "feedback_events": "personal",          # explicit, behaviour, outcome journal (ADR 0009)
    "outcome_events": "personal",           # outcome tracking (viewed, apply link, status)
    "job_feedback": "personal",             # personalization feedback (and its bridge rows)
    "exposure_log": "personal",             # visible exposures (ADR 0016)
    # -- derived from personal data
    "personalization_score_cache": "derived",  # left by the removed personalization; no longer written
    # Tables of the removed personal learning module (#250).
    "personal_model_state": "derived",      # personal model summary (ADR 0018)
    "ranking_shadow": "derived",            # production vs challenger positions per run (ADR 0019)
    "shadow_positive": "derived",           # one anchored positive per offer (ADR 0019)
    "personal_health": "derived",           # activation state, decision and monitor (ADR 0019)
    "s4_draw": "derived",                   # Découverte draw per run (ADR 0019)
    # -- control
    "db_migrations": "control",
    "app_versions": "control",
    "app_state": "control",                # left by the removed erasure; no longer written
    "erasure_jobs": "control",             # left by the removed erasure; no longer written
    # -- public: offers and what the engine computed from them
    "jobs": "public",
    "job_fts": "public",                    # FTS5 index over jobs (and its shadow tables below)
    "job_fts_config": "public",
    "job_fts_content": "public",
    "job_fts_data": "public",
    "job_fts_docsize": "public",
    "job_fts_idx": "public",
    "job_embeddings": "public",
    "job_scores": "public",
    "job_rejections": "public",
    "job_snapshots": "public",             # left by the removed decision journal; no longer written
    "job_decisions": "public",             # left by the removed decision journal; no longer written
    "job_provenance": "public",
    "strategy_versions": "public",         # left by the removed decision journal; no longer written
    "ai_analysis": "public",               # left by the removed local AI; no longer written
    "linkedin_staging": "public",          # left by the removed LinkedIn scanner; no longer written
    "hellowork_staging": "public",
    # -- operational
    "pipeline_runs": "operational",
    "ops_metrics_daily": "operational",    # left by the removed self-monitoring; no longer written
    "ops_alerts": "operational",           # left by the removed self-monitoring; no longer written
    "source_checkpoints": "operational",
    "source_breakers": "operational",
    "sources": "operational",
    "schedule_definitions": "operational",
    "schedule_executions": "operational",
    "linkedin_scan_runs": "operational",   # left by the removed LinkedIn scanner; no longer written
    "linkedin_scan_checkpoint": "operational",
    "hellowork_scan_runs": "operational",
    "hellowork_scan_checkpoint": "operational",
    "quality_jobs": "operational",         # left by the removed Quality page; no longer written
}

# Personal columns inside non-personal tables. ``jobs.application_status`` is the application tracker,
# ``jobs.seen_at`` says which offers the user opened.
PERSONAL_COLUMNS: dict[str, tuple[str, ...]] = {
    "jobs": ("application_status", "seen_at"),
    # left by the removed personal learning module (#250); no longer written
    "job_scores": ("personal_adjustment", "personal_model_version", "visible_position"),
}

# Separate read-only or developer databases. They never hold application-user activity, except the
# lab (removed; an older data folder may still hold its database), whose results may hold per-offer
# content derived from labels.
OTHER_DB_TABLES: dict[str, dict[str, DataClass]] = {
    "esco": {
        "esco_concepts": "public",
        "esco_fts": "public",
    },
    "lab": {
        "hypotheses": "operational",
        "candidate_strategies": "operational",
        "experiments": "operational",
        "approvals": "operational",
        "active_strategy": "operational",
        "agent_runs": "operational",
        "memory_items": "operational",
        "memory_status": "operational",
    },
}

# Files (relative to the data folder) that hold personal activity outside jobs.db.
PERSONAL_FILE_GLOBS: tuple[str, ...] = (
    "calibration/**/*",                     # Quality › Calibration answers and their backups
)


def all_classified_tables() -> dict[str, DataClass]:
    """Every classified table name, across databases."""
    out: dict[str, DataClass] = dict(JOBS_DB_TABLES)
    for tables in OTHER_DB_TABLES.values():
        out.update(tables)
    return out


def tables_of_class(*classes: DataClass) -> list[str]:
    """jobs.db tables of the given classes, sorted."""
    return sorted(t for t, c in JOBS_DB_TABLES.items() if c in classes)
