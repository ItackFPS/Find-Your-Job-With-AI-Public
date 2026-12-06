"""One answer to "is this source on" for every consumer (Phase B B4-A, finding P-001; owner decision D1).

Since issue #344 (owner 2026-12-05: unofficial sources are "always on") a source is on when
``config/sources.yaml`` provides it; no choice stored in ``data/settings.json`` turns it off. While a
source is off by configuration its stored offers are hidden: not re-injected, not scored, not listed.
Nothing is deleted; saved and tracked offers stay listed; configuring the source again brings the
offers back. Temporary databases, config directories and settings files only.
"""

from __future__ import annotations

import itertools
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.staged_sources import HelloWorkStagedSourceAdapter
from src.source_enablement import disabled_sources, source_configured, source_enabled
from tests.test_hellowork_persistence import _insert_job, _make_job_row

# "board" is an official source; hellowork and indeed are the unofficial ones. Every one follows
# sources.yaml alone.
SOURCES_YAML = """sources:
  - name: board
    type: greenhouse
    active: true
  - name: bundesagentur
    type: bundesagentur
    active: false
  - name: indeed
    type: indeed
    active: {indeed}
  - name: hellowork
    type: hellowork
    active: false
"""
UNOFFICIAL = ("hellowork", "indeed")
STORED = ("indeed", "indeed", "hellowork", "hellowork", "board")


def _config(tmp: Path, *, hellowork_listed: bool = True, indeed: bool = True, cfg: Path | None = None) -> Path:
    cfg = cfg or tmp / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    text = SOURCES_YAML.format(indeed=str(indeed).lower())
    if not hellowork_listed:
        text = text.split("  - name: hellowork")[0]
    (cfg / "sources.yaml").write_text(text, encoding="utf-8")
    return cfg


def _store_old_choice(settings: Path, **choices: bool) -> None:
    """What a 2.x install wrote in Settings › Sources (``unofficial_sources``): no longer read."""
    settings.write_text(json.dumps({"unofficial_sources": choices}), encoding="utf-8")


# -- the rule ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("configured,stored", list(itertools.product([True, False], [True, False, None])))
def test_a_switchable_source_is_on_when_configured(tmp_path: Path, configured, stored) -> None:
    cfg = _config(tmp_path, hellowork_listed=configured, indeed=configured)
    settings = tmp_path / "settings.json"
    if stored is not None:
        _store_old_choice(settings, hellowork=stored, indeed=stored)
    for source in UNOFFICIAL:
        assert source_configured(source, cfg) is configured, source
        assert source_enabled(source, cfg, settings) is configured, source
    off = disabled_sources(cfg, settings) & set(UNOFFICIAL)
    assert off == (set() if configured else set(UNOFFICIAL))


def test_a_stored_off_choice_no_longer_turns_a_source_off(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    settings = tmp_path / "settings.json"
    _store_old_choice(settings, hellowork=False, indeed=False)
    for source in UNOFFICIAL:
        assert source_enabled(source, cfg, settings) is True, source
    assert disabled_sources(cfg, settings) & set(UNOFFICIAL) == set()


def test_an_unofficial_source_is_on_without_any_settings_file(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    for source in UNOFFICIAL:
        assert source_enabled(source, cfg, None) is True, source
        assert source_enabled(source, cfg, tmp_path / "missing.json") is True, source


def test_removing_the_hellowork_entry_still_hides_its_stored_offers(tmp_path: Path) -> None:
    # The expert opt-out (README): delete the hellowork entry. HelloWork stays a known source that is
    # off, so its stored offers are hidden (D1) instead of becoming "unknown".
    cfg = _config(tmp_path, hellowork_listed=False)
    assert "hellowork" in disabled_sources(cfg, tmp_path / "settings.json")
    cfg_indeed_off = _config(tmp_path / "b", indeed=False)
    assert "indeed" in disabled_sources(cfg_indeed_off, None)


def test_official_sources_follow_sources_yaml(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    assert source_enabled("board", cfg, None) is True
    assert source_enabled("bundesagentur", cfg, None) is False
    assert source_enabled("not-listed", cfg, None) is False


def test_hellowork_is_configured_by_its_listing_not_its_active_flag(tmp_path: Path) -> None:
    # Its sources.yaml entry stays active: false on purpose (its own scanner collects it).
    cfg = _config(tmp_path)
    assert source_configured("hellowork", cfg) is True


def test_missing_or_broken_config_reads_as_off(tmp_path: Path) -> None:
    empty = tmp_path / "none"
    empty.mkdir()
    settings = tmp_path / "settings.json"
    _store_old_choice(settings, hellowork=True, indeed=True)
    for source in (*UNOFFICIAL, "board"):
        assert source_enabled(source, empty, settings) is False, source
    (empty / "sources.yaml").write_text("sources: [unclosed\n", encoding="utf-8")
    for source in (*UNOFFICIAL, "board"):
        assert source_enabled(source, empty, settings) is False, source


# -- every consumer agrees ---------------------------------------------------------------------------

def _store(tmp_path: Path) -> str:
    from src.storage.sqlite import Storage

    db = str(tmp_path / "jobs.db")
    s = Storage(db_path=db)
    s.init_db()
    s.close()
    conn = sqlite3.connect(db)
    for i, source in enumerate(STORED):
        _insert_job(conn, _make_job_row(f"{source}-{i}", f"{i:08d}", source=source))
    conn.close()
    return db


def _run_sees(db: str, cfg: Path, source: str) -> list[str]:
    """What a run sees of ``source``: the HelloWork staging snapshot (for hellowork) plus the
    stored offers the pipeline carries (issue #253, ``src/pipeline/carryover.py``)."""
    from src.pipeline.carryover import load_carryover
    from src.source_enablement import settings_path_for
    from src.storage.sqlite import Storage

    ids: set[str] = set()
    if source == "hellowork":
        adapter = HelloWorkStagedSourceAdapter(db_path=db, config_dir=str(cfg))
        try:
            ids = {j.id for j in adapter.snapshot_for_run("run-x")}
        finally:
            adapter.close()
    store = Storage(db_path=db)
    try:
        carried, _ = load_carryover(store, cfg, settings_path_for(db), exclude_ids=ids)
    finally:
        store.close()
    return sorted(ids | {j.id for j in carried if j.source == source})


@pytest.mark.parametrize("configured", [True, False])
def test_staged_adapters_and_rule_agree(tmp_path: Path, configured) -> None:
    db = _store(tmp_path)
    cfg = _config(tmp_path, hellowork_listed=configured, indeed=configured)
    settings = tmp_path / "settings.json"          # next to jobs.db: what the runner reads
    _store_old_choice(settings, hellowork=False, indeed=False)
    assert bool(_run_sees(db, cfg, "hellowork")) is configured
    assert bool(_run_sees(db, cfg, "indeed")) is configured
    assert source_enabled("indeed", cfg, settings) is configured


# -- D1: hide while off by configuration, on -> off -> on ---------------------------------------------

def _counts(db: str) -> dict[str, int]:
    conn = sqlite3.connect(db)
    try:
        return dict(conn.execute("SELECT source, COUNT(*) FROM jobs GROUP BY source").fetchall())
    finally:
        conn.close()


@pytest.fixture
def listing(isolated_app, tmp_path: Path):
    from src.storage.sqlite import Storage

    db = isolated_app.state.db_path
    Storage(db_path=db).init_db()
    conn = sqlite3.connect(db)
    for i, source in enumerate(STORED):
        _insert_job(conn, _make_job_row(f"{source}-{i}", f"{i:08d}", title="DevOps Engineer", source=source))
    conn.execute("INSERT INTO job_fts (id, title, description, company, skills) "
                 "SELECT id, title, '', company, '' FROM jobs")          # what Storage.save keeps in sync
    conn.commit()
    conn.close()
    cfg = Path(isolated_app.state.config_dir)
    _config(tmp_path, cfg=cfg)
    return TestClient(isolated_app), db, cfg


def _listed(client: TestClient, **params) -> set[str]:
    r = client.get("/api/jobs", params={"limit": 500, **params})
    assert r.status_code == 200
    return {j["id"] for j in r.json()}


def test_on_off_on_hides_and_restores_stored_offers_and_deletes_nothing(listing, tmp_path: Path) -> None:
    client, db, cfg = listing
    before = _counts(db)
    assert _listed(client) == {"indeed-0", "indeed-1", "hellowork-2", "hellowork-3", "board-4"}

    _config(tmp_path, hellowork_listed=False, cfg=cfg)
    assert _listed(client) == {"indeed-0", "indeed-1", "board-4"}
    assert _listed(client, q="DevOps") == {"indeed-0", "indeed-1", "board-4"}   # search too
    assert _counts(db) == before                                                 # nothing deleted

    _config(tmp_path, cfg=cfg)
    assert _listed(client) == {"indeed-0", "indeed-1", "hellowork-2", "hellowork-3", "board-4"}
    assert _counts(db) == before


def test_saved_and_tracked_offers_of_a_switched_off_source_stay_listed(listing, tmp_path: Path) -> None:
    from src.storage.sqlite import Storage

    client, db, cfg = listing
    _config(tmp_path, hellowork_listed=False, indeed=False, cfg=cfg)
    assert client.post("/api/jobs/indeed-0/feedback", json={"type": "saved"}).status_code == 201
    s = Storage(db_path=db)
    s.update_application_status("hellowork-2", "applied")
    s.close()
    assert _listed(client) == {"indeed-0", "hellowork-2", "board-4"}
    assert "indeed-0" in _listed(client, saved_only=True)
    # A single offer stays reachable by its id whatever the configuration says.
    assert client.get("/api/jobs/indeed-1").status_code == 200


def test_a_switched_off_source_is_not_reinjected_into_a_run(tmp_path: Path) -> None:
    db = _store(tmp_path)
    cfg = _config(tmp_path)
    assert _run_sees(db, cfg, "hellowork") == ["hellowork-2", "hellowork-3"]
    _config(tmp_path, hellowork_listed=False, cfg=cfg)
    assert _run_sees(db, cfg, "hellowork") == []
    assert _run_sees(db, cfg, "indeed") == ["indeed-0", "indeed-1"]      # the other source is untouched
    _config(tmp_path, cfg=cfg)
    assert _run_sees(db, cfg, "hellowork") == ["hellowork-2", "hellowork-3"]
