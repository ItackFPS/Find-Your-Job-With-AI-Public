"""Supprimer toutes les données is gone (issue #344, owner Q7: "Remove all code now").

A "Delete all" an older version left pending is set aside once at start, never finished (owner, F4:
"Log + document (Recommended)"): the state file is renamed, the lab markers it wrote are lifted, a
warning is logged, and the app starts normally.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PENDING = "DELETE_ALL_PENDING.json"
ABANDONED = "DELETE_ALL_PENDING.abandoned.json"


@pytest.fixture
def app_in_data(isolated_app, tmp_path, monkeypatch):
    """The app with its database in ``<tmp>/install/data``, so the pending file sits in ``<tmp>/install``."""
    data = tmp_path / "install" / "data"
    (data / "lab").mkdir(parents=True)
    monkeypatch.setitem(isolated_app.state._state, "db_path", str(data / "jobs.db"))
    return isolated_app, data


def _leave_a_pending_delete_all(data: Path) -> Path:
    state = data.parent / PENDING
    state.write_text(json.dumps({"state": "BLOCKED", "paths": [str(data / "jobs.db")]}), encoding="utf-8")
    for marker in (data / "LAB_SUSPENDED", data / "lab" / "LAB_SUSPENDED"):
        marker.write_text("", encoding="utf-8")
    return state


def test_routes_are_gone(isolated_app):
    with TestClient(isolated_app) as client:
        assert client.get("/api/privacy/delete-all").status_code == 404
        assert client.post("/api/privacy/delete-all", json={"confirm": True}).status_code in (404, 405)
        assert client.post("/api/privacy/delete-all/retry").status_code in (404, 405)


def test_a_leftover_pending_file_is_set_aside_once_and_the_app_starts(app_in_data, caplog):
    app, data = app_in_data
    state = _leave_a_pending_delete_all(data)
    before = state.read_text(encoding="utf-8")
    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        assert client.get("/api/session").status_code == 200           # the database opens
    assert not state.exists()
    assert (data.parent / ABANDONED).read_text(encoding="utf-8") == before   # kept as evidence, unchanged
    assert not (data / "LAB_SUSPENDED").exists() and not (data / "lab" / "LAB_SUSPENDED").exists()
    assert (data / "jobs.db").exists()
    assert sum("did not finish" in r.getMessage() for r in caplog.records) == 1

    caplog.clear()
    with caplog.at_level(logging.WARNING), TestClient(app) as client:  # a second start: nothing to say
        assert client.get("/api/session").status_code == 200
    assert not any("did not finish" in r.getMessage() for r in caplog.records)


def test_a_failing_rename_is_logged_and_the_app_still_starts(app_in_data, caplog, monkeypatch):
    app, data = app_in_data
    state = _leave_a_pending_delete_all(data)

    def refuse(self, target):  # noqa: ANN001
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "rename", refuse)
    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        assert client.get("/api/session").status_code == 200
    assert state.exists()                                                # tried again at the next start
    assert any("could not set aside DELETE_ALL_PENDING.json" in r.getMessage() for r in caplog.records)
    assert (data / "jobs.db").exists()
