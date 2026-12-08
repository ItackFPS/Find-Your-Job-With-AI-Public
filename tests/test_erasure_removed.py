"""Effacer mon activité is gone: no erasure routes, no session/generation token, no write lock.

An erasure an older version left unfinished (its ``ERASURE_PENDING`` marker beside the database) is
set aside once at start, never finished: the marker is renamed, a warning is logged, the app starts.
"""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

MARKER = "ERASURE_PENDING"
ABANDONED = "ERASURE_PENDING.abandoned"


@pytest.fixture
def app_in_data(isolated_app, tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setitem(isolated_app.state._state, "db_path", str(data / "jobs.db"))
    return isolated_app, data


def test_routes_and_token_are_gone(isolated_app):
    with TestClient(isolated_app) as client:
        assert client.get("/api/privacy/erase").status_code == 404
        assert client.post("/api/privacy/erase", json={"confirm": True}).status_code in (404, 405)
        assert client.post("/api/privacy/erase/retry").status_code in (404, 405)
        assert client.get("/api/session").status_code == 404
        response = client.get("/api/settings/data")
    assert "x-erasure-generation" not in response.headers


def test_a_leftover_marker_is_set_aside_once_and_writes_are_not_locked(app_in_data, caplog):
    app, data = app_in_data
    marker = data / MARKER
    marker.write_text('{"erasure_id": "e1"}', encoding="utf-8")
    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        # no 423 "erasure_running": a write reaches its route
        assert client.post("/api/settings/data/cleanup", json={"older_than_days": 90}).status_code != 423
    assert not marker.exists()
    assert (data / ABANDONED).read_text(encoding="utf-8") == '{"erasure_id": "e1"}'
    assert sum("'Erase my activity' did not finish" in r.getMessage() for r in caplog.records) == 1

    caplog.clear()
    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
    assert not any("did not finish" in r.getMessage() for r in caplog.records)
