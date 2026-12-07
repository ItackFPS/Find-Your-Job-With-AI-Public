"""Issue #268: once, after a backup, delete the accepted decisions (and their scores) recorded
before #201 under an id with no ``jobs`` row while a stored row has the same source and content
hash (P-031 duplicates). Cleanup history, rejected decisions and decisions the user's feedback
points at are kept. All databases are temporary."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from src.decisions.storage import DecisionStorage
from src.storage import orphan_repair
from src.storage.orphan_repair import MARKER, repair_duplicate_orphans
from src.storage.runs import RunStorage
from src.storage.sqlite import Storage
from tests.legacy_feedback import create_feedback_table

NOW = "2026-11-01T00:00:00+00:00"

# A repairable orphan: the query of the plan's step 3, without the feedback line.
REPAIRABLE = """
    SELECT COUNT(*) FROM job_decisions d
    WHERE d.outcome = 'accepted' AND d.source IS NOT NULL AND d.content_hash IS NOT NULL
      AND d.content_hash != ''
      AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.id = d.job_id)
      AND EXISTS (SELECT 1 FROM jobs j WHERE j.source = d.source AND j.content_hash = d.content_hash)
"""


def _init(db: Path, journal: bool = True) -> None:
    for cls in (Storage, RunStorage):
        s = cls(db_path=str(db))
        s.init_db()
        s.close()
    if journal:
        DecisionStorage(str(db)).init_db()


def _decide(conn: sqlite3.Connection, job: str, content_hash: str, outcome: str = "accepted",
            run_id: str = "R1", source: str = "greenhouse", decision_id: str | None = None) -> None:
    conn.execute(
        "INSERT INTO job_decisions (decision_id, schema_version, run_id, job_id, decided_at, outcome, "
        "deciding_stage, strategy_version, evidence_json, conflicts_json, signals_json, stage_trace_json, "
        "source, content_hash) VALUES (?,1,?,?,?,?,'scoring','s','[]','[]','{}','[]',?,?)",
        (decision_id or f"d-{job}-{outcome}", run_id, job, NOW, outcome, source, content_hash))
    conn.execute("INSERT INTO job_scores (id, run_id, job_id, final_score) VALUES (?,?,?,0.9)",
                 (f"s-{job}-{run_id}", run_id, job))


def _seed(db: Path) -> None:
    """Stored row A (greenhouse, h1); B = P-031 duplicate of A; C = offer removed by cleanup."""
    _init(db)
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO jobs (id, source, company, title, description, discovered_at, content_hash, "
        "first_seen_at, last_seen_at, status) VALUES ('A','greenhouse','Acme','Dev','x',?,'h1',?,?,'active')",
        (NOW, NOW, NOW))
    conn.execute("INSERT INTO pipeline_runs (id, started_at, completed_at, status, stats_json) "
                 "VALUES ('R1',?,?,'completed','{}')", (NOW, NOW))
    _decide(conn, "B", "h1")
    _decide(conn, "C", "h2")
    conn.commit()
    conn.close()


def _rows(db: Path, sql: str) -> list[tuple]:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def _decision_jobs(db: Path) -> list[str]:
    return sorted(r[0] for r in _rows(db, "SELECT job_id FROM job_decisions"))


def _score_jobs(db: Path) -> list[str]:
    return sorted(r[0] for r in _rows(db, "SELECT job_id FROM job_scores"))


def _marked(db: Path) -> bool:
    return bool(_rows(db, f"SELECT 1 FROM db_migrations WHERE name = '{MARKER}'"))


def _backups(db: Path) -> list[Path]:
    return sorted((db.parent / "backups").glob(f"{db.stem}-orphan-repair-*.db"))


def test_deletes_only_the_bug_duplicates_after_a_backup(tmp_path):
    db = tmp_path / "jobs.db"
    _seed(db)

    result = repair_duplicate_orphans(str(db))

    assert result == {"decisions": 1, "scores": 1}
    assert _decision_jobs(db) == ["C"]
    assert _score_jobs(db) == ["C"]
    assert [r[0] for r in _rows(db, "SELECT id FROM jobs")] == ["A"]
    backups = _backups(db)
    assert len(backups) == 1
    assert [r[0] for r in _rows(backups[0], "SELECT job_id FROM job_decisions WHERE job_id = 'B'")] == ["B"]
    assert _rows(db, REPAIRABLE) == [(0,)]
    assert _marked(db)


def test_a_decision_with_feedback_is_kept(tmp_path):
    db = tmp_path / "jobs.db"
    _seed(db)
    create_feedback_table(str(db))
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO feedback_events (event_id, schema_version, reason_vocab_version, job_id, decision_id, "
        "signal_class, type, reasons_json, source, occurred_at, metadata_json) "
        "VALUES ('e1',1,1,'B','d-B-accepted','explicit','like','[]','ui',?,'{}')", (NOW,))
    conn.commit()
    conn.close()

    repair_duplicate_orphans(str(db))

    assert _decision_jobs(db) == ["B", "C"]
    assert _score_jobs(db) == ["B", "C"]
    assert _backups(db) == []  # B was the only candidate: nothing deleted, no copy
    assert _marked(db)


def test_nothing_is_deleted_when_the_backup_fails(tmp_path, monkeypatch):
    db = tmp_path / "jobs.db"
    _seed(db)
    real = orphan_repair.backup_database
    monkeypatch.setattr(orphan_repair, "backup_database", lambda *a, **k: None)

    assert repair_duplicate_orphans(str(db)) is None
    assert _decision_jobs(db) == ["B", "C"]
    assert _score_jobs(db) == ["B", "C"]
    assert not _marked(db)

    monkeypatch.setattr(orphan_repair, "backup_database", real)
    repair_duplicate_orphans(str(db))
    assert _decision_jobs(db) == ["C"]
    assert _marked(db)


def test_runs_once(tmp_path):
    db = tmp_path / "jobs.db"
    _seed(db)
    repair_duplicate_orphans(str(db))
    conn = sqlite3.connect(db)
    _decide(conn, "D", "h1")
    conn.commit()
    conn.close()

    assert repair_duplicate_orphans(str(db)) is None
    assert _decision_jobs(db) == ["C", "D"]
    assert len(_backups(db)) == 1


def test_no_copy_when_nothing_to_repair(tmp_path):
    db = tmp_path / "jobs.db"
    _seed(db)
    conn = sqlite3.connect(db)
    conn.execute("DELETE FROM job_decisions WHERE job_id = 'B'")
    conn.execute("DELETE FROM job_scores WHERE job_id = 'B'")
    conn.commit()
    conn.close()

    repair_duplicate_orphans(str(db))

    assert not (tmp_path / "backups").exists()
    assert _decision_jobs(db) == ["C"]
    assert _score_jobs(db) == ["C"]
    assert _marked(db)


def test_database_without_a_journal(tmp_path):
    db = tmp_path / "jobs.db"
    _init(db, journal=False)

    assert repair_duplicate_orphans(str(db)) is None
    assert _marked(db)
    assert not (tmp_path / "backups").exists()


def test_a_rejected_decision_is_kept(tmp_path):
    db = tmp_path / "jobs.db"
    _seed(db)
    conn = sqlite3.connect(db)
    _decide(conn, "B", "h1", outcome="rejected", run_id="R0")
    conn.commit()
    conn.close()

    repair_duplicate_orphans(str(db))

    assert sorted(r[0] for r in _rows(db, "SELECT outcome FROM job_decisions WHERE job_id = 'B'")) == ["rejected"]
    assert sorted(r[0] for r in _rows(db, "SELECT run_id FROM job_scores WHERE job_id = 'B'")) == ["R0"]


def test_app_start_repairs(isolated_app):
    from fastapi.testclient import TestClient

    db = Path(isolated_app.state.db_path)
    _seed(db)

    with TestClient(isolated_app):
        pass

    assert "B" not in _decision_jobs(db)
    assert len(_backups(db)) == 1



def _block_decision_deletes(db: Path) -> None:
    conn = sqlite3.connect(db)
    conn.execute("CREATE TRIGGER no_delete BEFORE DELETE ON job_decisions "
                 "BEGIN SELECT RAISE(ABORT, 'delete refused'); END")
    conn.commit()
    conn.close()


def test_same_hash_from_another_source_is_kept(tmp_path):
    db = tmp_path / "jobs.db"
    _seed(db)
    conn = sqlite3.connect(db)
    _decide(conn, "E", "h1", source="lever")  # A has h1 too, but from greenhouse
    conn.commit()
    conn.close()

    assert repair_duplicate_orphans(str(db)) == {"decisions": 1, "scores": 1}
    assert _decision_jobs(db) == ["C", "E"]
    assert _score_jobs(db) == ["C", "E"]


def test_every_run_of_a_duplicate_is_deleted_but_unprovable_scores_stay(tmp_path):
    db = tmp_path / "jobs.db"
    _seed(db)
    conn = sqlite3.connect(db)
    _decide(conn, "B", "h1", run_id="R2", decision_id="d-B-R2")
    conn.execute("INSERT INTO job_scores (id, run_id, job_id, final_score) VALUES ('s-B-R3','R3','B',0.9)")
    conn.commit()
    conn.close()

    assert repair_duplicate_orphans(str(db)) == {"decisions": 2, "scores": 2}
    assert _decision_jobs(db) == ["C"]
    assert sorted(_rows(db, "SELECT job_id, run_id FROM job_scores")) == [("B", "R3"), ("C", "R1")]


def test_a_failed_delete_changes_nothing(tmp_path):
    db = tmp_path / "jobs.db"
    _seed(db)
    _block_decision_deletes(db)

    with pytest.raises(sqlite3.Error):
        repair_duplicate_orphans(str(db))

    assert _decision_jobs(db) == ["B", "C"]
    assert _score_jobs(db) == ["B", "C"]
    assert not _marked(db)


def test_a_jobs_row_appearing_before_the_delete_keeps_the_decision(tmp_path, monkeypatch):
    db = tmp_path / "jobs.db"
    _seed(db)
    real = orphan_repair.backup_database

    def backup_then_store_b(conn, *args, **kwargs):
        conn.execute(
            "INSERT INTO jobs (id, source, company, title, description, discovered_at, content_hash, "
            "first_seen_at, last_seen_at, status) VALUES ('B','greenhouse','Acme','Dev','x',?,'h9',?,?,'active')",
            (NOW, NOW, NOW))
        return real(conn, *args, **kwargs)

    monkeypatch.setattr(orphan_repair, "backup_database", backup_then_store_b)

    assert repair_duplicate_orphans(str(db)) is None
    assert _decision_jobs(db) == ["B", "C"]
    assert _score_jobs(db) == ["B", "C"]
    assert _marked(db)


def test_a_retry_after_a_failed_delete_reuses_the_copy(tmp_path, monkeypatch):
    db = tmp_path / "jobs.db"
    _seed(db)
    _block_decision_deletes(db)
    real = orphan_repair.backup_database
    calls: list[int] = []

    def backup_later_each_time(*args, **kwargs):  # distinct names: one per second of start-up
        calls.append(1)
        return real(*args, now=datetime(2026, 11, 1, tzinfo=UTC) + timedelta(seconds=len(calls)), **kwargs)

    monkeypatch.setattr(orphan_repair, "backup_database", backup_later_each_time)

    for _ in range(2):
        with pytest.raises(sqlite3.Error):
            repair_duplicate_orphans(str(db))
    assert len(_backups(db)) == 1

    conn = sqlite3.connect(db)
    conn.execute("DROP TRIGGER no_delete")
    conn.commit()
    conn.close()
    assert repair_duplicate_orphans(str(db)) == {"decisions": 1, "scores": 1}
    assert len(_backups(db)) == 1
    assert _rows(_backups(db)[0], "SELECT job_id FROM job_decisions WHERE job_id = 'B'") == [("B",)]
