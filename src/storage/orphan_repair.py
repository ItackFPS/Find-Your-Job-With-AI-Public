"""One-shot repair of the duplicate orphan decisions left by databases older than #201 (issue #268).

Before #201 an offer collected again under a new id could be skipped by its content hash: its
accepted decision and score were recorded under the new id, while the ``jobs`` row kept the old
one (P-031). Those decisions point at an id no list can show. This deletes them, with their
scores, once per database, after a full copy of it to ``<database folder>/backups/``.

Only provable duplicates go: an accepted decision whose id has no ``jobs`` row while a stored row
has the same source and content hash (the rule of ``align_stored_ids``). Kept: rejected decisions,
accepted decisions of offers removed by Settings > Data cleanup (no stored row with that hash),
decisions referenced by user feedback, and the feedback and exposure rows themselves.
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from src.storage.migrations import _DDL_MIGRATIONS_TABLE, backup_database

logger = logging.getLogger(__name__)

# Recorded in ``db_migrations``; permanent — never rename it, or databases would run it again.
MARKER = "delete_duplicate_orphan_decisions"

_CANDIDATES = """
    SELECT d.decision_id, d.run_id, d.job_id FROM job_decisions d
    WHERE d.outcome = 'accepted' AND d.source IS NOT NULL AND d.content_hash IS NOT NULL
      AND d.content_hash != ''
      AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.id = d.job_id)
      AND EXISTS (SELECT 1 FROM jobs j WHERE j.source = d.source AND j.content_hash = d.content_hash)
"""
_WITHOUT_FEEDBACK = """
      AND NOT EXISTS (SELECT 1 FROM feedback_events f WHERE f.decision_id = d.decision_id)
"""


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def _mark(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT OR IGNORE INTO db_migrations (name) VALUES (?)", (MARKER,))


def _earlier_copy(db_path: Path, decision_ids: list[str]) -> Path | None:
    """The newest ``orphan-repair`` copy of this database that still holds every decision to
    delete, or None. A failed delete is rolled back, so the copy made before it is still a full
    backup of what the next attempt deletes; reusing it keeps failed starts from piling up copies."""
    if (db_path.parent / "ERASURE_PENDING").exists():
        return None  # backup_database refuses then; so does the reuse
    for copy in sorted((db_path.parent / "backups").glob(f"{db_path.stem}-orphan-repair-*.db"), reverse=True):
        try:
            conn = sqlite3.connect(f"{copy.resolve().as_uri()}?mode=ro", uri=True)
            try:
                held = {row[0] for row in conn.execute("SELECT decision_id FROM job_decisions")}
            finally:
                conn.close()
        except sqlite3.Error:
            continue
        if held.issuperset(decision_ids):
            return copy
    return None


def repair_duplicate_orphans(db_path: str) -> dict[str, int] | None:
    """Delete the duplicate orphan decisions and their scores, once, after a backup.

    Returns the counts deleted, or None when nothing was deleted (already done, nothing to
    delete, or the backup could not be made — then the repair is tried again at the next call)."""
    conn = sqlite3.connect(db_path, timeout=30)
    try:
        conn.execute(_DDL_MIGRATIONS_TABLE)
        conn.commit()
        if conn.execute("SELECT 1 FROM db_migrations WHERE name = ?", (MARKER,)).fetchone():
            return None
        columns = ({row[1] for row in conn.execute("PRAGMA table_info(job_decisions)")}
                   if _has_table(conn, "job_decisions") else set())
        if not {"source", "content_hash"} <= columns or not _has_table(conn, "jobs"):
            _mark(conn)
            conn.commit()
            return None
        query = _CANDIDATES + (_WITHOUT_FEEDBACK if _has_table(conn, "feedback_events") else "")
        candidates = conn.execute(query).fetchall()
        if not candidates:
            _mark(conn)
            conn.commit()
            return None
        backup = _earlier_copy(Path(db_path), [row[0] for row in candidates])
        if backup is not None:
            logger.info("Duplicate orphan repair: reusing the backup %s made before an earlier failed attempt.",
                        backup)
        else:
            backup = backup_database(conn, Path(db_path), "deleting duplicate orphan decisions (#268)",
                                     label="orphan-repair")
        if backup is None:
            logger.warning("Duplicate orphan decisions kept: no backup could be made; retried at the next start.")
            return None
        decisions = scores = 0
        has_scores = _has_table(conn, "job_scores")
        with conn:
            for decision_id, run_id, job_id in candidates:
                if has_scores:
                    scores += conn.execute(
                        "DELETE FROM job_scores WHERE run_id = ? AND job_id = ? "
                        "AND NOT EXISTS (SELECT 1 FROM jobs WHERE id = ?)",
                        (run_id, job_id, job_id)).rowcount
                # Re-checked here: a jobs row may have appeared for the id since the selection.
                decisions += conn.execute(
                    "DELETE FROM job_decisions WHERE decision_id = ? "
                    "AND NOT EXISTS (SELECT 1 FROM jobs WHERE id = ?)",
                    (decision_id, job_id)).rowcount
            _mark(conn)
        if not decisions and not scores:
            return None
        result = {"decisions": decisions, "scores": scores}
        logger.warning("Deleted %d duplicate orphan decision(s) and %d score(s) (#268); backup: %s",
                       result["decisions"], result["scores"], backup)
        return result
    finally:
        conn.close()
