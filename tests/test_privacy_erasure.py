"""Erase my activity: resumable, verified erasure job (ADR 0015)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.privacy import erasure
from src.storage import app_state
from src.storage.data_classes import JOBS_DB_TABLES
from src.storage.migrations import backup_database
from src.models.job import Job
from src.storage.sqlite import Storage
from tests.legacy_feedback import add_exposure, add_feedback_event


def _job(job_id: str) -> Job:
    return Job(id=job_id, source="test", source_job_id=job_id, canonical_url=f"https://example.test/{job_id}",
               title="Développeur Python", company="ACME", description="Poste de développeur.",
               location="Lyon")


def _seed(db: str) -> list[str]:
    """Jobs, a (legacy) journal, exposures, a tracker status, an old backup and calibration answers."""
    s = Storage(db_path=db)
    s.init_db()
    for j in ("j1", "j2", "j3"):
        s.upsert_job(_job(j))
    s.update_application_status("j1", "applied")
    s.close()
    at = "2026-10-01T00:00:00+00:00"
    ids = [add_feedback_event(db, "j1", None, "saved", at, signal_class="behavior"),
           add_feedback_event(db, "j2", None, "hidden", at, signal_class="behavior"),
           add_feedback_event(db, "j3", None, "interested", at)]
    add_exposure(db, "j1")
    conn = sqlite3.connect(db)
    try:
        backup_database(conn, Path(db), "test", now=datetime(2026, 1, 1, tzinfo=UTC))
    finally:
        conn.close()
    cal = Path(db).parent / "calibration" / "real-v2"
    cal.mkdir(parents=True)
    (cal / "calibration_answers.jsonl").write_text('{"label": 1}\n', encoding="utf-8")
    return ids


def _count(db: str, sql: str) -> int:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql).fetchone()[0]
    finally:
        conn.close()


@pytest.fixture
def db(tmp_path) -> str:
    path = str(tmp_path / "jobs.db")
    _seed(path)
    return path


def test_erasure_job_table_is_control():
    assert JOBS_DB_TABLES["erasure_jobs"] == "control"
    assert "feedback_events" in erasure.scope_tables() and "jobs" not in erasure.scope_tables()


def test_the_default_scope_keeps_the_tracker_and_the_calibration_answers(db):
    """Owner decision D6 (2026-11-14): a default erase deletes neither; the user ticks them."""
    assert erasure.Scope() == erasure.Scope(keep_tracker=True, erase_calibration=False, purge_lab=False)
    from src.api.routes.privacy import EraseIn

    body = EraseIn(confirm=True)
    assert body.keep_tracker is True
    assert not hasattr(body, "erase_calibration")      # issue #344, owner Q5: calibration is always kept
    erasure.request(db, erasure.Scope())
    st = erasure.run(db)
    assert st["state"] == "COMPLETE", st
    assert _count(db, "SELECT COUNT(*) FROM jobs WHERE application_status = 'applied'") == 1
    assert (Path(db).parent / "calibration" / "real-v2" / "calibration_answers.jsonl").exists()
    assert _count(db, "SELECT COUNT(*) FROM feedback_events") == 0


def test_full_erasure_reaches_complete_and_verifies(db):
    old = app_state.current(db)
    erasure.request(db, erasure.Scope(keep_tracker=False, erase_calibration=True))
    assert erasure.pending(db)
    st = erasure.run(db)
    assert st["state"] == "COMPLETE", st
    assert not st["pending"] and not erasure.pending(db)
    assert st["verification"] == {"rows": True, "wal": True, "bytes": True, "copies": True, "generation": True}
    assert st["counts"]["feedback_events"] == 3 and st["counts"]["jobs.application_status"] == 1
    assert st["inventory"]["sampled_ids"] == 3
    present = {r for r in erasure.scope_tables()
               if _count(db, f"SELECT COUNT(*) FROM sqlite_master WHERE name = '{r}'")}
    assert {"feedback_events", "exposure_log"} <= present
    for table in present:
        assert _count(db, f"SELECT COUNT(*) FROM {table}") == 0
    assert _count(db, "SELECT COUNT(*) FROM jobs") == 3                         # offers stay
    assert _count(db, "SELECT COUNT(*) FROM jobs WHERE application_status IS NOT NULL") == 0
    assert not list((Path(db).parent / "backups").glob("*.db"))
    assert not (Path(db).parent / "calibration").exists()
    assert app_state.current(db).erasure_generation == old.erasure_generation + 1
    # the journal is append-only again
    add_feedback_event(db, "j2", None, "saved", "2026-10-02T00:00:00+00:00", signal_class="behavior")
    conn = sqlite3.connect(db)
    try:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("DELETE FROM feedback_events")
    finally:
        conn.close()


def test_erasure_removes_the_users_stance_from_the_legacy_decision_journal(db):
    # Phase B B11: on a real copy the journal kept the stance (with its feedback event id) and the
    # erasure stopped at BLOCKED, verification_failed: bytes.
    import json

    conn = sqlite3.connect(db)
    try:
        # the legacy journal table an older database still holds (the decision journal was removed)
        conn.execute("CREATE TABLE job_decisions (decision_id TEXT PRIMARY KEY, schema_version INTEGER, run_id TEXT,"
                     " job_id TEXT, decided_at TEXT, outcome TEXT, deciding_stage TEXT, strategy_version TEXT,"
                     " evidence_json TEXT, conflicts_json TEXT, signals_json TEXT, stage_trace_json TEXT)")
        event_id = conn.execute("SELECT event_id FROM feedback_events WHERE job_id = 'j3'").fetchone()[0]
        basis = "explicit:interested"
        signals = {"assessment": {"state": "review", "reasons": [
            f"the user's own feedback ({basis}) says they want this job; a rejection that contradicts it is reviewed",
            "evidence contradicts itself"], "conflicts": [f"user feedback ({basis}) vs pipeline rejection"],
            "signals": {"rules": 0.4, "user": {"stance": "wants", "basis": basis, "event_id": event_id,
                                               "at": "2026-11-01T10:00:00"}}}}
        conflicts = [{"dimensions": [], "description": f"user feedback ({basis}) vs pipeline rejection"},
                     {"dimensions": ["salary"], "description": "salary below the minimum"}]
        conn.execute("INSERT INTO job_decisions (decision_id, schema_version, run_id, job_id, decided_at, outcome,"
                     " deciding_stage, strategy_version, evidence_json, conflicts_json, signals_json,"
                     " stage_trace_json) VALUES ('d1', 1, 'r1', 'j3', '2026-11-01', 'rejected', 'filter', 's',"
                     " '[]', ?, ?, '[]')", (json.dumps(conflicts), json.dumps(signals)))
        conn.commit()
    finally:
        conn.close()
    erasure.request(db, erasure.Scope(keep_tracker=False, erase_calibration=True))
    st = erasure.run(db)
    assert st["state"] == "COMPLETE", st
    assert st["counts"]["job_decisions.user_stance"] == 1
    conn = sqlite3.connect(db)
    try:
        sig, conf = conn.execute("SELECT signals_json, conflicts_json FROM job_decisions").fetchone()
    finally:
        conn.close()
    a = json.loads(sig)["assessment"]
    assert a["signals"] == {"rules": 0.4, "user": None}
    assert a["reasons"] == ["evidence contradicts itself"] and a["conflicts"] == []
    assert json.loads(conf) == [{"dimensions": ["salary"], "description": "salary below the minimum"}]
    assert event_id.encode() not in Path(db).read_bytes()


def test_keep_tracker_and_calibration_options(db):
    erasure.request(db, erasure.Scope(keep_tracker=True, erase_calibration=False))
    st = erasure.run(db)
    assert st["state"] == "COMPLETE", st
    assert _count(db, "SELECT COUNT(*) FROM jobs WHERE application_status = 'applied'") == 1
    assert (Path(db).parent / "calibration" / "real-v2" / "calibration_answers.jsonl").exists()
    assert _count(db, "SELECT COUNT(*) FROM feedback_events") == 0


@pytest.mark.parametrize("crash_after", erasure.STATES[1:-1])
def test_resumes_after_a_crash_at_every_step(db, crash_after):
    erasure.request(db, erasure.Scope())
    st = erasure.run(db, stop_after=crash_after)
    assert st["state"] == crash_after and erasure.pending(db)
    st = erasure.run(db)
    assert st["state"] == "COMPLETE", st
    assert all(st["verification"].values())
    assert st["attempts"] == 2
    assert app_state.current(db).erasure_generation == 1                    # incremented once


def test_crash_inside_db_erased_rolls_back(db, monkeypatch):
    erasure.request(db, erasure.Scope())
    erasure.run(db, stop_after="INVENTORIED")

    def boom(conn):
        raise RuntimeError("power cut")
    monkeypatch.setattr(app_state, "increment_generation", boom)
    with pytest.raises(RuntimeError):
        erasure.run(db)
    assert _count(db, "SELECT COUNT(*) FROM feedback_events") == 3            # nothing half-erased
    assert _count(db, "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE 'feedback_events_no_%'") == 2
    monkeypatch.undo()
    assert erasure.run(db)["state"] == "COMPLETE"


def test_blocked_keeps_last_step_and_retry_finishes(db):
    erasure.request(db, erasure.Scope())

    def busy():
        raise erasure.Blocked("pipeline_busy: test")
    st = erasure.run(db, quiesce=busy)
    assert st["state"] == "BLOCKED" and st["last_state"] == "REQUESTED"
    assert st["last_error"].startswith("pipeline_busy")
    assert _count(db, "SELECT COUNT(*) FROM feedback_events") == 3
    st = erasure.run(db)
    assert st["state"] == "COMPLETE" and st["last_error"] is None


def test_backup_refused_while_pending(db):
    erasure.request(db, erasure.Scope())
    conn = sqlite3.connect(db)
    try:
        assert backup_database(conn, Path(db), "migration") is None
    finally:
        conn.close()


def test_verification_fails_when_a_sampled_id_survives(db, monkeypatch):
    erasure.request(db, erasure.Scope())
    erasure.run(db, stop_after="COPIES_REMOVED")
    survivor = erasure._read_marker(db)["sample"][0]
    conn = sqlite3.connect(db)
    try:
        with conn:
            conn.execute("UPDATE jobs SET description = ? WHERE id = 'j3'", (survivor,))
    finally:
        conn.close()
    st = erasure.run(db)
    assert st["state"] == "BLOCKED" and st["last_error"] == "verification_failed: bytes"
    assert erasure.pending(db)


def test_api_erase_flow_and_423(isolated_app):
    with TestClient(isolated_app) as client:
        db = isolated_app.state.db_path
        _seed(db)
        isolated_app.state.erasure_sync = True
        assert client.get("/api/privacy/erase").json()["state"] is None
        assert client.post("/api/privacy/erase", json={}).status_code == 400
        # a pending erasure locks writes but not the privacy routes
        erasure.request(db, erasure.Scope())
        r = client.patch("/api/jobs/j1/application-status", json={"application_status": "interview"})
        assert r.status_code == 423 and r.json()["detail"] == "erasure_running"
        assert client.post("/api/privacy/erase", json={"confirm": True}).status_code == 409
        r = client.post("/api/privacy/erase/retry")
        assert r.status_code == 202
        st = client.get("/api/privacy/erase").json()
        assert st["state"] == "COMPLETE" and st["pending"] is False and st["running"] is False
        assert client.post("/api/privacy/erase/retry").status_code == 409
        # a new erasure through the API
        r = client.post("/api/privacy/erase", json={"confirm": True, "keep_tracker": True})
        assert r.status_code == 202 and r.json()["state"] == "COMPLETE"
        assert r.headers["X-Erasure-Generation"].endswith(":2")
        assert client.patch("/api/jobs/j1/application-status",
                            json={"application_status": "interview"}).status_code == 200


def test_the_api_ignores_erase_calibration_and_keeps_calibration_answers(isolated_app):
    """Issue #344, owner Q5 ("Tracker checkbox only"): the calibration answers are always kept; an
    older client that still sends ``erase_calibration`` is ignored."""
    with TestClient(isolated_app) as client:
        db = isolated_app.state.db_path
        _seed(db)
        isolated_app.state.erasure_sync = True
        r = client.post("/api/privacy/erase", json={"confirm": True, "keep_tracker": False, "erase_calibration": True})
        assert r.status_code == 202 and r.json()["state"] == "COMPLETE"
    assert (Path(db).parent / "calibration" / "real-v2" / "calibration_answers.jsonl").exists()
    assert _count(db, "SELECT COUNT(*) FROM feedback_events") == 0
    assert _count(db, "SELECT COUNT(*) FROM jobs WHERE application_status = 'applied'") == 0


def test_startup_resumes_a_pending_erasure(isolated_app):
    db = isolated_app.state.db_path
    Path(db).parent.mkdir(parents=True, exist_ok=True)
    _seed(db)
    erasure.request(db, erasure.Scope())
    erasure.run(db, stop_after="QUIESCED")
    with TestClient(isolated_app) as client:
        assert client.get("/api/privacy/erase").json()["state"] == "COMPLETE"
    assert _count(db, "SELECT COUNT(*) FROM feedback_events") == 0
