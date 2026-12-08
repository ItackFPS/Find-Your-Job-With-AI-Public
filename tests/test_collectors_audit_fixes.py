"""Collector config wiring: top-level source fields reach the collector config.

(The RSS collector these tests also covered was removed.)
"""

from __future__ import annotations


import pytest

from src.pipeline.orchestrator import _build_collector_config

class TestMainCollectorConfigWiring:
    """Verify src/main.py actually forwards careers_url/board_identifier to
    collectors instead of only the previously-used nested "config" dict."""

    def test_build_collector_config_includes_top_level_fields(self) -> None:
        source_config = {
            "name": "example-rss",
            "type": "rss",
            "careers_url": "https://jobs.example.com/jobs/rss",
            "board_identifier": None,
            "config": {},
        }
        merged = _build_collector_config(source_config)

        assert merged["careers_url"] == "https://jobs.example.com/jobs/rss"
        assert merged["type"] == "rss"

    def test_nested_config_overrides_top_level_on_collision(self) -> None:
        source_config = {
            "name": "x",
            "careers_url": "https://top-level.example/jobs",
            "config": {"careers_url": "https://nested.example/jobs"},
        }
        merged = _build_collector_config(source_config)
        assert merged["careers_url"] == "https://nested.example/jobs"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
