"""Phase NOW / I4 regression tests: the collector registry must never
misleadingly imply a dead/broken collector is available.

Background: src/collectors/registry.py registered 5 collector types with no
corresponding entry anywhere in config/sources.yaml. "linkedin" targeted a
LinkedIn endpoint that doesn't exist; it was quarantined, then deleted with the
rest of the LinkedIn integration (owner decision, 2026-11-24). The other four
(greenhouse, lever, smartrecruiters, workingnomads) were never configured and
were removed in the 2026-12 cleanup.
"""

from __future__ import annotations

import pytest

from src.collectors.registry import CollectorRegistry


class TestDeadCollectorQuarantine:
    def test_linkedin_is_not_a_registered_collector_type(self) -> None:
        """No sources.yaml entry can reference the broken collector — a typo
        like `type: linkedin` in config must fail loudly (KeyError via
        get_collector_class), not silently resolve to dead code."""
        reg = CollectorRegistry()
        assert "linkedin" not in reg.list_collectors()
        with pytest.raises(KeyError):
            reg.get_collector_class("linkedin")


class TestNeverConfiguredCollectorsRemoved:
    """greenhouse, lever, smartrecruiters and workingnomads were registered but never configured;
    they were removed in the 2026-12 cleanup. A config listing them is skipped, not failed."""

    @pytest.mark.parametrize("collector_type", ["greenhouse", "lever", "smartrecruiters", "workingnomads"])
    def test_not_registered_and_skipped(self, collector_type: str) -> None:
        from src.collectors.registry import REMOVED_SOURCE_TYPES

        assert collector_type not in CollectorRegistry().list_collectors()
        assert "removed" in REMOVED_SOURCE_TYPES[collector_type]


class TestRemovedSourceTypes:
    """2.0 plan F1.4: APEC and the Welcome to the Jungle browser collector
    were removed. A 1.x config that still lists them is skipped, with one line
    per run saying why, instead of reporting a failed source on every run."""

    @pytest.mark.parametrize("collector_type", ["apec", "wttj"])
    def test_removed_type_is_not_registered(self, collector_type: str) -> None:
        from src.collectors.registry import REMOVED_SOURCE_TYPES

        reg = CollectorRegistry()
        assert collector_type not in reg.list_collectors()
        assert "removed in 2.0" in REMOVED_SOURCE_TYPES[collector_type]

    def test_old_config_listing_removed_sources_is_skipped_not_failed(
        self, tmp_path, monkeypatch, caplog
    ) -> None:
        import logging
        from unittest.mock import MagicMock, patch

        from src.pipeline.orchestrator import run_pipeline

        monkeypatch.delenv("FRANCE_TRAVAIL_CLIENT_ID", raising=False)
        monkeypatch.delenv("FRANCE_TRAVAIL_CLIENT_SECRET", raising=False)
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        (config_dir / "sources.yaml").write_text(
            "sources:\n"
            "  - name: apec\n    type: apec\n    active: true\n    config: {}\n"
            "  - name: wttj\n    type: wttj\n    active: true\n    config: {}\n"
            "  - name: typo\n    type: no_such_type\n    active: true\n    config: {}\n",
            encoding="utf-8",
        )
        mock_embed = MagicMock()
        mock_embed.embed.return_value = [0.1] * 384
        mock_embed.compute_semantic_score.return_value = 0.5
        mock_embed.compute_job_semantic_score.return_value = 0.5
        with caplog.at_level(logging.WARNING, logger="src.pipeline.orchestrator"), patch(
            "src.embeddings.embedding.EmbeddingService", return_value=mock_embed
        ):
            result = run_pipeline(db_path=str(tmp_path / "test.db"), config_dir=str(config_dir))

        assert result.status == "completed", f"Pipeline failed: {result.error}"
        for name in ("apec", "wttj"):
            row = result.stats.by_source[name]
            assert (row["status"], row["collected"], row["errors"]) == ("skipped", 0, 0)
            assert "removed in 2.0" in row["reason"]
            assert not any(e.startswith(f"Type de source inconnu « {name} »") for e in result.stats.errors)
            skip_lines = [r for r in caplog.records if r.getMessage().startswith(f"Skipping source {name}:")]
            assert len(skip_lines) == 1
        # A type that never existed (a typo) still fails visibly.
        assert result.stats.by_source["typo"]["status"] == "failed"
        assert any("Type de source inconnu « no_such_type »" in e for e in result.stats.errors)
