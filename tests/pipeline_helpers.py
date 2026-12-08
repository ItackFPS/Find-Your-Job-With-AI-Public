"""Shared helpers for tests that run the real ``run_pipeline()`` offline.

Embeddings are replaced by a deterministic fake so the whole pipeline (including semantic
matching) runs without a model download. Temporary config directories and databases only.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from unittest.mock import patch

from src.embeddings.embedding import BatchEmbeddingResult, EmbeddingService
from src.evaluation.dataset import load_dataset
from tests.fixtures.profiles import TEST_PROFILE_PATH

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "tests" / "fixtures" / "evaluation" / "datasets" / "synthetic-ai-filter-50"


class _FakeEmbeddingService(EmbeddingService):
    """Deterministic 8-d hash embeddings; no model download."""

    def __init__(self, *a, **k) -> None:       # noqa: D107 — no model, no cache
        super().__init__(model_name="fake")

    @staticmethod
    def _vec(text: str) -> list[float]:
        h = hashlib.sha256(text.encode()).digest()
        return [(b + 1) / 256 for b in h[:8]]

    def embed(self, text: str) -> list[float]:       # type: ignore[override]
        return self._vec(text)

    def embed_batch(self, texts, ids=None):          # type: ignore[override]
        return BatchEmbeddingResult(ids=list(ids or range(len(texts))), vectors=[self._vec(t) for t in texts])


def _config_dir(tmp: Path, extra: dict[str, str] | None = None) -> Path:
    """A config directory with the test profile and the tracked filters/scoring/semantic files."""
    cfg = tmp / "config"
    cfg.mkdir()
    shutil.copy(TEST_PROFILE_PATH, cfg / "profile.yaml")
    for name in ("filters.yaml", "scoring.yaml", "semantic_config.yaml"):
        shutil.copy(ROOT / "config" / name, cfg / name)
    for name, text in (extra or {}).items():
        (cfg / name).write_text(text, encoding="utf-8")
    return cfg


def _pipeline(db: Path, cfg: Path):
    """One pipeline run with run id "run" on the synthetic dataset, fake embeddings."""
    from src.pipeline.orchestrator import run_pipeline

    with patch("src.embeddings.embedding.EmbeddingService", _FakeEmbeddingService):
        result = run_pipeline(db_path=str(db), config_dir=str(cfg), run_id="run",
                              prefetched_hellowork_jobs=load_dataset(DS).build_jobs())
    assert result.status == "completed", result.error
    return result
