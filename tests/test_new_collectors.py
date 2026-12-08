"""The collector registry: only the shipped collectors are registered."""

from __future__ import annotations

from src.collectors.registry import CollectorRegistry


class TestRegistry:
    def test_removed_collectors_are_not_registered(self) -> None:
        names = CollectorRegistry().list_collectors()
        for removed in ("remoteok", "jobicy", "weworkremotely", "workingnomads", "bundesagentur",
                        "arbetsformedlingen", "smartrecruiters", "greenhouse", "lever", "remote", "rss"):
            assert removed not in names
        assert set(names) == {"france_travail", "france_travail_web", "indeed", "hellowork"}

    def test_removed_types_are_skipped_with_a_reason(self) -> None:
        from src.collectors.registry import REMOVED_SOURCE_TYPES
        for removed in ("workingnomads", "bundesagentur", "arbetsformedlingen", "smartrecruiters",
                        "greenhouse", "lever", "remote", "rss"):
            assert "removed" in REMOVED_SOURCE_TYPES[removed]
