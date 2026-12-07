"""INV-2 and the log rule of ADR 0015: personal data never leaves the install, and never reaches logs.

1. **Socket guard.** Recording personal activity through the API and running the pipeline over a
   database that holds it opens no non-loopback network connection.
(The feedback journal, with its reasons and notes, was removed; application status changes are
the personal activity left.)
"""

from __future__ import annotations

import ipaddress
import socket
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from tests.test_decision_journal_orchestrator import DS, _config_dir, _FakeEmbeddingService

def _is_loopback(address: object) -> bool:
    host = address[0] if isinstance(address, tuple) else address
    if not isinstance(host, str):
        return True  # AF_UNIX path or similar local endpoint
    if host in ("localhost", "testserver"):
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False  # a host name: resolving it would already be a network lookup


@pytest.fixture
def outbound(monkeypatch):
    """Record (and refuse) every non-loopback connection attempt."""
    attempts: list[object] = []
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def connect(self, address):
        if not _is_loopback(address):
            attempts.append(address)
            raise OSError("network disabled by INV-2 test")
        return real_connect(self, address)

    def connect_ex(self, address):
        if not _is_loopback(address):
            attempts.append(address)
            return 111
        return real_connect_ex(self, address)

    def getaddrinfo(host, *args, **kwargs):
        if host is not None and not _is_loopback(host):
            attempts.append(host)
            raise OSError("name resolution disabled by INV-2 test")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    return attempts


def _run_pipeline(tmp_path, db: str):
    from src.evaluation.dataset import load_dataset
    from src.pipeline.orchestrator import run_pipeline

    cfg = _config_dir(tmp_path, None)
    with patch("src.embeddings.embedding.EmbeddingService", _FakeEmbeddingService):
        result = run_pipeline(db_path=db, config_dir=str(cfg),
                              prefetched_hellowork_jobs=load_dataset(DS).build_jobs())
    assert result.status == "completed", result.error
    return cfg


def _personal_session(client: TestClient, job_ids: list[str]) -> None:
    for job_id, status in zip(job_ids, ("applied", "interview", "rejected"), strict=False):
        r = client.patch(f"/api/jobs/{job_id}/application-status", json={"application_status": status})
        assert r.status_code in (200, 204), r.text


def _stored_job_ids(db: str, n: int) -> list[str]:
    import sqlite3

    conn = sqlite3.connect(db)
    try:
        return [r[0] for r in conn.execute("SELECT id FROM jobs ORDER BY id LIMIT ?", (n,))]
    finally:
        conn.close()


def test_personal_activity_and_pipeline_open_no_outbound_socket(tmp_path, isolated_app, outbound):
    db = isolated_app.state.db_path
    _run_pipeline(tmp_path, db)
    with TestClient(isolated_app) as client:
        _personal_session(client, _stored_job_ids(db, 6))
    # a second run over a database that now holds personal activity
    (tmp_path / "config").rename(tmp_path / "config-1")
    _run_pipeline(tmp_path, db)
    assert outbound == [], f"non-loopback connections attempted: {outbound}"


def test_guard_detects_an_outbound_connection(outbound):
    with pytest.raises(OSError):
        socket.create_connection(("192.0.2.1", 9), timeout=0.5)
    assert outbound

