"""Issue #84: database migrations in one place (src/storage/migrations.py).

* ``ensure_columns`` adds only the missing columns, in order, and is idempotent.
* ``apply_data_migrations`` runs each named migration once, in order, and records it.
* ``jobs.db`` from before the added columns is upgraded exactly as before the
  refactor: the columns are added, the two recorded one-shot migrations run once,
  and a database that already recorded them runs nothing again.

Temporary databases only.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from src.storage.migrations import (
    JOBS_COLUMNS,
    JOBS_DATA_MIGRATIONS,
    DataMigration,
    apply_data_migrations,
    ensure_columns,
)


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]


def test_ensure_columns_adds_only_missing_ones_in_order() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (id TEXT, b TEXT)")
    assert ensure_columns(conn, "t", {"a": "TEXT", "b": "TEXT", "c": "INTEGER NOT NULL DEFAULT 0"}) == ["a", "c"]
    assert _columns(conn, "t") == ["id", "b", "a", "c"]
    assert ensure_columns(conn, "t", {"a": "TEXT", "c": "INTEGER NOT NULL DEFAULT 0"}) == []


def test_data_migrations_run_once_in_order_and_are_recorded() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE log (step TEXT)")
    migrations = (
        DataMigration("first", ("INSERT INTO log VALUES ('first')",)),
        DataMigration("second", ("INSERT INTO log VALUES ('second-a')", "INSERT INTO log VALUES ('second-b')")),
    )
    assert apply_data_migrations(conn, migrations) == ["first", "second"]
    assert apply_data_migrations(conn, migrations) == []
    assert [r[0] for r in conn.execute("SELECT step FROM log")] == ["first", "second-a", "second-b"]
    assert {r[0] for r in conn.execute("SELECT name FROM db_migrations")} == {"first", "second"}


def test_migration_names_are_unique() -> None:
    names = [m.name for m in JOBS_DATA_MIGRATIONS]
    assert len(names) == len(set(names))
    # Renaming one would run it again on every existing database.
    assert names[:2] == ["purge_jobs_without_canonical_url", "normalize_linkedin_fr_to_france"]


def _old_jobs_db(path: Path) -> None:
    """A jobs.db as it was before the added columns and the migrations table."""
    from src.storage.sqlite import Storage

    Storage(db_path=str(path)).init_db()
    Storage._initialized_paths.discard(str(path.resolve()))
    conn = sqlite3.connect(str(path))
    for column in JOBS_COLUMNS:
        conn.execute(f"ALTER TABLE jobs DROP COLUMN {column}")
    conn.execute("DROP TABLE db_migrations")
    conn.execute("DROP TABLE app_versions")
    for job_id, source, countries in (("j1", "linkedin", '["FR"]'), ("j2", "eures", '["FR"]')):
        conn.execute(
            "INSERT INTO jobs (id, source, title, countries, content_hash, discovered_at) VALUES (?, ?, 'Dev', ?, '', '2026-10-01')",
            (job_id, source, countries),
        )
    conn.commit()
    conn.close()


def _init(path: Path) -> sqlite3.Connection:
    from src.storage.sqlite import Storage

    Storage._initialized_paths.discard(str(path.resolve()))
    storage = Storage(db_path=str(path))
    storage.init_db()
    storage.close()
    return sqlite3.connect(str(path))


def test_an_old_jobs_db_is_upgraded_as_before(tmp_path: Path) -> None:
    db = tmp_path / "jobs.db"
    _old_jobs_db(db)
    conn = _init(db)
    assert set(JOBS_COLUMNS) <= set(_columns(conn, "jobs"))
    assert {r[0] for r in conn.execute("SELECT name FROM db_migrations")} == {m.name for m in JOBS_DATA_MIGRATIONS}
    # The purge kept only EURES (it never has a URL); the LinkedIn row had none.
    assert [r[0] for r in conn.execute("SELECT id FROM jobs ORDER BY id")] == ["j2"]
    conn.close()


def test_recorded_migrations_do_not_run_again(tmp_path: Path) -> None:
    db = tmp_path / "jobs.db"
    conn = _init(db)
    conn.execute(
        "INSERT INTO jobs (id, source, title, countries, content_hash, discovered_at) "
        "VALUES ('j3', 'linkedin', 'Dev', '[\"FR\"]', '', '2026-10-01')"
    )
    conn.commit()
    conn.close()

    conn = _init(db)
    assert conn.execute("SELECT countries FROM jobs WHERE id = 'j3'").fetchone() == ('["FR"]',)
    conn.close()


# ---- a copy on every version change, whatever the size (M1) ----------------------------------


def _version(monkeypatch, value: str) -> None:
    monkeypatch.setattr("src.storage.sqlite.APP_VERSION", value)


def _upgrade_copies(db: Path) -> list[Path]:
    return sorted((db.parent / "backups").glob("jobs-upgrade-*.db"))


def test_a_small_existing_database_is_copied_before_it_is_changed(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "jobs.db"
    _old_jobs_db(db)
    _version(monkeypatch, "2.0.0")
    _init(db).close()
    (copy,) = _upgrade_copies(db)
    assert copy.name.startswith("jobs-upgrade-2.0.0-")
    conn = sqlite3.connect(str(copy))
    # the copy predates every step: added columns absent, purged row present
    assert "valid_through" not in _columns(conn, "jobs")
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone() == (2,)
    conn.close()


def test_a_new_database_needs_no_copy(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "jobs.db"
    _version(monkeypatch, "2.0.0")
    _init(db).close()
    assert not (tmp_path / "backups").exists()


def test_the_copy_is_made_once_per_version(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "jobs.db"
    _old_jobs_db(db)
    _version(monkeypatch, "2.0.0")
    _init(db).close()
    _init(db).close()
    assert len(_upgrade_copies(db)) == 1
    _version(monkeypatch, "2.1.0")
    _init(db).close()
    assert len(_upgrade_copies(db)) == 2


def test_routine_backups_never_rotate_an_upgrade_copy_away(tmp_path: Path, monkeypatch) -> None:
    from src.storage.migrations import backup_database

    db = tmp_path / "jobs.db"
    _old_jobs_db(db)
    _version(monkeypatch, "2.0.0")
    conn = _init(db)
    for hour in (1, 2, 3, 4):
        backup_database(conn, db, "cleanup", datetime(2026, 11, 8, hour, tzinfo=UTC))
    conn.close()
    assert len(_upgrade_copies(db)) == 1
    assert len([p for p in (tmp_path / "backups").glob("jobs-2*.db")]) == 2


def test_without_a_copy_nothing_is_migrated_and_it_is_tried_again(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "jobs.db"
    _old_jobs_db(db)
    _version(monkeypatch, "2.0.0")
    monkeypatch.setattr("src.storage.migrations.backup_database", lambda *a, **k: None)
    conn = _init(db)
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone() == (2,)  # the purge has not run
    conn.close()

    monkeypatch.undo()
    _version(monkeypatch, "2.0.0")
    conn = _init(db)
    assert len(_upgrade_copies(db)) == 1
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone() == (1,)  # migrated now
    conn.close()


def test_a_large_database_is_copied_only_once_during_an_upgrade(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "jobs.db"
    _old_jobs_db(db)
    _version(monkeypatch, "2.0.0")
    monkeypatch.setattr("src.storage.migrations.BACKUP_MIN_BYTES", 0)
    _init(db).close()
    assert len(list((tmp_path / "backups").iterdir())) == 1


def test_an_old_job_provenance_gains_the_scopes_column(tmp_path: Path) -> None:
    """Issue #287: ``job_provenance.scopes`` is added to an existing database, rows kept with NULL
    scopes (recorded before the fix), and nothing is recorded as a data migration."""
    from src.storage.migrations import JOB_PROVENANCE_COLUMNS

    db = tmp_path / "jobs.db"
    _init(db).close()
    conn = sqlite3.connect(str(db))
    conn.execute("ALTER TABLE job_provenance DROP COLUMN scopes")
    conn.execute("INSERT INTO job_provenance (job_id, source, first_seen_at, last_seen_at) "
                 "VALUES ('j1', 'greenhouse', '2026-11-01', '2026-11-02')")
    migrations_before = {r[0] for r in conn.execute("SELECT name FROM db_migrations")}
    conn.commit()
    conn.close()

    conn = _init(db)
    assert set(JOB_PROVENANCE_COLUMNS) <= set(_columns(conn, "job_provenance"))
    assert conn.execute("SELECT job_id, source, last_seen_at, scopes FROM job_provenance").fetchall() == [
        ("j1", "greenhouse", "2026-11-02", None)]
    assert {r[0] for r in conn.execute("SELECT name FROM db_migrations")} == migrations_before
    columns = _columns(conn, "job_provenance")
    conn.close()
    conn = _init(db)                                     # idempotent: nothing added again
    assert _columns(conn, "job_provenance") == columns
    conn.close()


# ---- tables of removed features are dropped, after a copy (2026-12 cleanup) ---------------------


def _db_with_removed_feature_tables(path: Path) -> None:
    """An up-to-date jobs.db that still holds tables an older version wrote, and a tracked offer."""
    conn = _init(path)
    conn.execute("DELETE FROM db_migrations WHERE name = 'drop_removed_feature_tables'")
    conn.execute("CREATE TABLE feedback_events (id TEXT PRIMARY KEY, job_id TEXT, type TEXT)")
    conn.execute("INSERT INTO feedback_events VALUES ('f1', 'j1', 'interested')")
    conn.execute("CREATE TABLE job_snapshots (id TEXT PRIMARY KEY, payload TEXT)")
    conn.execute("INSERT INTO job_snapshots VALUES ('s1', 'x')")
    conn.execute("CREATE TABLE ai_analysis (job_id TEXT PRIMARY KEY)")
    conn.execute("CREATE INDEX idx_ai ON ai_analysis(job_id)")
    conn.execute(
        "INSERT INTO jobs (id, source, title, countries, content_hash, discovered_at, canonical_url, "
        "application_status) VALUES ('j1', 'indeed', 'Dev', '[]', '', '2026-10-01', 'https://x/1', 'applied')"
    )
    conn.commit()
    conn.close()


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def test_tables_of_removed_features_are_dropped_after_a_copy(tmp_path: Path, monkeypatch) -> None:
    from src.storage.migrations import REMOVED_FEATURE_TABLES

    db = tmp_path / "jobs.db"
    _db_with_removed_feature_tables(db)
    monkeypatch.setattr("src.storage.migrations.BACKUP_MIN_BYTES", 0)   # copied whatever its size
    conn = _init(db)
    assert not _tables(conn) & set(REMOVED_FEATURE_TABLES)
    assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'idx_ai'").fetchone() is None
    # offers and the application tracker are untouched
    assert conn.execute("SELECT id, application_status FROM jobs").fetchall() == [("j1", "applied")]
    conn.close()
    (copy,) = sorted((tmp_path / "backups").glob("jobs-2*.db"))
    old = sqlite3.connect(str(copy))
    assert {"feedback_events", "job_snapshots", "ai_analysis"} <= _tables(old)   # the history stays in the copy
    assert old.execute("SELECT type FROM feedback_events").fetchall() == [("interested",)]
    old.close()


def test_without_a_copy_the_tables_of_removed_features_stay(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "jobs.db"
    _db_with_removed_feature_tables(db)
    monkeypatch.setattr("src.storage.migrations.BACKUP_MIN_BYTES", 0)
    monkeypatch.setattr("src.storage.migrations.backup_database", lambda *a, **k: None)
    conn = _init(db)
    assert {"feedback_events", "job_snapshots", "ai_analysis"} <= _tables(conn)
    conn.close()


def test_no_table_the_application_creates_is_dropped(tmp_path: Path) -> None:
    from src.storage.data_classes import JOBS_DB_TABLES
    from src.storage.migrations import REMOVED_FEATURE_TABLES

    assert set(REMOVED_FEATURE_TABLES) <= set(JOBS_DB_TABLES)
    conn = _init(tmp_path / "jobs.db")
    assert not _tables(conn) & set(REMOVED_FEATURE_TABLES)
    conn.close()
