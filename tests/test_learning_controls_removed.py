"""Apprentissage is gone (issue #344, owner Q4): no pause/reset routes, no recorded-activity view,
and the session no longer reports learning switches."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_learning_routes_are_gone(isolated_app):
    with TestClient(isolated_app) as client:
        assert client.get("/api/privacy/learning").status_code == 404
        assert client.put("/api/privacy/learning/pause", json={"paused": True}).status_code in (404, 405)
        assert client.post("/api/privacy/learning/reset", json={"confirm": True}).status_code in (404, 405)
        assert client.get("/api/privacy/recorded").status_code == 404


def test_session_has_no_learning_fields(isolated_app):
    with TestClient(isolated_app) as client:
        session = client.get("/api/session").json()
    assert set(session) == {"data_epoch", "erasure_generation", "token"}
