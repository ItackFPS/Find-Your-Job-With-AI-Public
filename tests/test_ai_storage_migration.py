"""Schema migration of the ``ai_analysis`` table (issue #277).

``AIAnalysisStorage.init_db`` adds ``content_hash``/``profile_version`` to
databases created before those columns existed. A failing ALTER TABLE must
surface instead of being silently swallowed.
"""

from __future__ import annotations

import sqlite3

import pytest

from src.ai.storage import AIAnalysisStorage

_OLD_SCHEMA = """
    CREATE TABLE ai_analysis (
        id TEXT PRIMARY KEY,
        job_id TEXT NOT NULL,
        analysis JSON NOT NULL,
        prompt_version TEXT NOT NULL,
        model_identifier TEXT,
        status TEXT NOT NULL DEFAULT 'success',
        error_message TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_ai_analysis_job_id ON ai_analysis(job_id);
    CREATE INDEX idx_ai_analysis_status ON ai_analysis(status);
    CREATE INDEX idx_ai_analysis_prompt_version ON ai_analysis(prompt_version);
    INSERT INTO ai_analysis (id, job_id, analysis, prompt_version, created_at, updated_at)
    VALUES ('a1', 'job-1', '{}', 'v1', '2026-01-01', '2026-01-01');
"""


def _make_old_db(path) -> None:
    conn = sqlite3.connect(str(path))
    conn.executescript(_OLD_SCHEMA)
    conn.commit()
    conn.close()


def _columns(path) -> list[str]:
    conn = sqlite3.connect(str(path))
    try:
        return [row[1] for row in conn.execute("PRAGMA table_info(ai_analysis)")]
    finally:
        conn.close()


def test_init_db_adds_missing_columns_and_keeps_rows(tmp_path):
    db = tmp_path / "jobs.db"
    _make_old_db(db)

    storage = AIAnalysisStorage(str(db))
    storage.init_db()
    storage.close()

    cols = _columns(db)
    assert "content_hash" in cols
    assert "profile_version" in cols
    conn = sqlite3.connect(str(db))
    rows = conn.execute("SELECT id, content_hash, profile_version FROM ai_analysis").fetchall()
    conn.close()
    assert rows == [("a1", "", "")]


def test_init_db_twice_is_a_no_op(tmp_path):
    db = tmp_path / "jobs.db"
    storage = AIAnalysisStorage(str(db))
    storage.init_db()
    before = _columns(db)
    storage.init_db()
    storage.close()

    assert _columns(db) == before
    assert before.count("content_hash") == 1
    assert before.count("profile_version") == 1


def test_init_db_surfaces_migration_errors(tmp_path):
    """A real ALTER TABLE failure (here: read-only database) must raise."""
    db = tmp_path / "jobs.db"
    _make_old_db(db)

    storage = AIAnalysisStorage(str(db))
    storage._conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            storage.init_db()
    finally:
        storage.close()

    assert "content_hash" not in _columns(db)
