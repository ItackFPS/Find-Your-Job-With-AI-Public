"""The ``feedback_events`` and ``exposure_log`` tables an older database may still hold.

The feedback journal was removed, but the decision journal, the orphan repair and the erasure still
read these tables when they exist. Tests create them, and add rows to them, with these helpers
(the schema is the one the removed ``src/feedback`` package wrote, append-only triggers included).
"""

from __future__ import annotations

import json
import sqlite3
import uuid


def create_feedback_table(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS feedback_events (
                event_id TEXT PRIMARY KEY,
                schema_version INTEGER NOT NULL,
                reason_vocab_version INTEGER NOT NULL,
                job_id TEXT NOT NULL,
                decision_id TEXT,
                strategy_version TEXT,
                signal_class TEXT NOT NULL,
                type TEXT NOT NULL,
                reasons_json TEXT NOT NULL,
                note TEXT,
                source TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                client_event_id TEXT, generation INTEGER, client_instance_id TEXT, client_seq INTEGER,
                client_created_at TEXT, client_time_trusted INTEGER, superseded INTEGER NOT NULL DEFAULT 0
            )""")
        conn.executescript("""
            CREATE TRIGGER IF NOT EXISTS feedback_events_no_update
                BEFORE UPDATE ON feedback_events
                BEGIN SELECT RAISE(ABORT, 'feedback_events is append-only'); END;
            CREATE TRIGGER IF NOT EXISTS feedback_events_no_delete
                BEFORE DELETE ON feedback_events
                BEGIN SELECT RAISE(ABORT, 'feedback_events is append-only'); END;
            CREATE TABLE IF NOT EXISTS exposure_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                surface TEXT NOT NULL,
                position INTEGER,
                visible_ms INTEGER,
                sort_key TEXT,
                randomized INTEGER NOT NULL DEFAULT 0,
                session_id TEXT,
                generation INTEGER NOT NULL,
                client_created_at TEXT,
                occurred_at TEXT NOT NULL,
                compacted INTEGER NOT NULL DEFAULT 0
            );
        """)
        conn.commit()
    finally:
        conn.close()


def add_feedback_event(db_path: str, job_id: str, decision_id: str | None, type_: str, occurred_at: str,
                       signal_class: str = "explicit") -> str:
    """Add one event → its ``event_id``."""
    create_feedback_table(db_path)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO feedback_events (event_id, schema_version, reason_vocab_version, job_id, decision_id, "
            "strategy_version, signal_class, type, reasons_json, note, source, occurred_at, metadata_json) "
            "VALUES (?, 1, 1, ?, ?, NULL, ?, ?, '[]', NULL, 'ui', ?, ?)",
            (event_id := str(uuid.uuid4()), job_id, decision_id, signal_class, type_, occurred_at, json.dumps({})))
        conn.commit()
    finally:
        conn.close()
    return event_id


def add_exposure(db_path: str, job_id: str, surface: str = "jobs", occurred_at: str = "2026-10-01T00:00:00+00:00") -> None:
    create_feedback_table(db_path)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("INSERT INTO exposure_log (job_id, surface, position, visible_ms, session_id, generation, "
                     "occurred_at) VALUES (?, ?, 1, 1500, 'sess-1', 0, ?)", (job_id, surface, occurred_at))
        conn.commit()
    finally:
        conn.close()
