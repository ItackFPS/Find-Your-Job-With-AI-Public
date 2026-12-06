"""Every configured source is collected without a user action (issue #344, owner 2026-12-05/06:
the collection freeze is deleted completely). A fresh install and an upgraded install collect at once."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]

SOURCES = """sources:
  - name: france-travail
    type: france_travail
    active: true
    config: {}
  - name: france-travail-web
    type: france_travail_web
    active: true
    config: {}
"""


def _config(tmp: Path) -> Path:
    from tests.fixtures.profiles import TEST_PROFILE_PATH

    cfg = tmp / "config"
    cfg.mkdir()
    shutil.copy(TEST_PROFILE_PATH, cfg / "profile.yaml")
    for name in ("filters.yaml", "scoring.yaml", "semantic_config.yaml", "personalization.yaml"):
        shutil.copy(ROOT / "config" / name, cfg / name)
    (cfg / "sources.yaml").write_text(SOURCES, encoding="utf-8")
    return cfg


def test_fresh_settings_file_collects_every_configured_source(tmp_path: Path) -> None:
    from src.pipeline import preflight
    from src.pipeline.preflight import FranceTravailPreflight

    cfg = _config(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text("{}", encoding="utf-8")
    ft_ok = FranceTravailPreflight(enabled=True, credentials="OK", authentication="OK", status="READY")
    with patch.object(preflight, "_check_france_travail", return_value=ft_ok) as checked:
        result = preflight.run_preflight(str(cfg), settings_path=settings)
    checked.assert_called_once()                    # the France Travail API is checked, not skipped
    assert result.ready is True
    assert result.skip_reasons == {}


def test_api_has_no_collection_routes(isolated_app) -> None:
    with TestClient(isolated_app) as client:
        assert client.get("/api/collection/status").status_code == 404
        assert client.post("/api/collection/hellowork/reactivate").status_code in (404, 405)


def test_app_start_writes_no_collection_freeze_state(isolated_app, tmp_path: Path) -> None:
    with TestClient(isolated_app) as client:
        assert client.get("/api/health").status_code == 200
    settings = tmp_path / "settings.json"
    stored = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    assert "collection_freeze" not in stored
