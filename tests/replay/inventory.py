"""Orphan inventory (Phase B B2-B): references to an offer that has no ``jobs`` row, per table.

Read-only (the database is opened ``mode=ro``). Counts only, never offer content. Used by the replay
report before and after each run, so "zero NEW orphans" can be checked against what already existed.

What counts as an orphan (an offer the application refers to but cannot show): ``job_scores`` rows
whose offer has no row (scores exist only for accepted offers, which are always stored: P-031).

    python -m tests.replay.inventory <database>
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

QUERIES: dict[str, tuple[str, str]] = {
    "scores": ("job_scores",
               "SELECT COUNT(*) FROM job_scores s WHERE NOT EXISTS (SELECT 1 FROM jobs j WHERE j.id = s.job_id)"),
    "score_offers": ("job_scores",
                     "SELECT COUNT(DISTINCT s.job_id) FROM job_scores s "
                     "WHERE NOT EXISTS (SELECT 1 FROM jobs j WHERE j.id = s.job_id)"),
}


def inventory(db_path: str | Path) -> dict[str, int | None]:
    """Orphan counts per kind. A table that does not exist yet holds no reference: 0. ``None`` only
    when the database has no ``jobs`` table (nothing to check against)."""
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        out: dict[str, int | None] = {}
        for name, (table, sql) in QUERIES.items():
            if "jobs" not in tables:
                out[name] = None
            else:
                out[name] = int(conn.execute(sql).fetchone()[0]) if table in tables else 0
        return out
    finally:
        conn.close()


def new_orphans(before: dict[str, int | None], after: dict[str, int | None]) -> dict[str, int | None]:
    return {k: (None if before.get(k) is None or after.get(k) is None else int(after[k]) - int(before[k]))  # type: ignore[arg-type]
            for k in QUERIES}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__.splitlines()[-1].strip())
    print(json.dumps(inventory(sys.argv[1]), indent=2))
