"""Collector registry.

Maps source names to their collector classes. This is the central registry
that allows the pipeline to dynamically load and instantiate collectors by name.
"""

from __future__ import annotations

import logging

from src.collectors.base import BaseCollector

logger = logging.getLogger(__name__)

# Source types that shipped earlier and were removed. A config written for an
# earlier release may still list them; the pipeline skips such a source with this
# reason instead of reporting it as failed. Offers they collected stay stored.
_REMOVE_HINT = "it is skipped, and offers it found stay saved"
REMOVED_SOURCE_TYPES: dict[str, str] = {
    "apec": "APEC was removed in 2.0 (its bot protection blocks every "
    f"request); {_REMOVE_HINT}",
    "wttj": "Welcome to the Jungle was removed in 2.0 (its firewall blocks "
    f"every request); {_REMOVE_HINT}",
    "eures": f"EURES was removed (owner decision, 2026-11-24); {_REMOVE_HINT}",
}
# Collectors no shipped config ever turned on, removed in the 2026-12 cleanup.
for _type, _label in (("bundesagentur", "Bundesagentur"), ("arbetsformedlingen", "Arbetsförmedlingen"),
                      ("greenhouse", "Greenhouse"), ("lever", "Lever"), ("smartrecruiters", "SmartRecruiters"),
                      ("workingnomads", "Working Nomads"), ("remote", "The remote/RSS collector"),
                      ("rss", "The remote/RSS collector")):
    REMOVED_SOURCE_TYPES[_type] = f"{_label} was removed (never turned on); {_REMOVE_HINT}"


class CollectorRegistry:
    """Central registry for all job collectors."""

    def __init__(self) -> None:
        self._collectors: dict[str, type[BaseCollector]] = {}
        self._register_default_collectors()

    def _register_default_collectors(self) -> None:
        """Register built-in collector implementations."""
        from src.collectors.france_travail import FranceTravailCollector
        from src.collectors.france_travail_web import FranceTravailWebCollector
        from src.collectors.hellowork import HelloWorkCollector

        self._collectors["france_travail"] = FranceTravailCollector
        self._collectors["france_travail_web"] = FranceTravailWebCollector
        # Indeed: httpx-based GraphQL API (no browser needed).
        from src.collectors.indeed import IndeedCollector
        self._collectors["indeed"] = IndeedCollector
        # HelloWork: httpx-based, discovers via domain/metier listing pages and
        # extracts via schema.org/JobPosting JSON-LD (no API, no browser needed).
        self._collectors["hellowork"] = HelloWorkCollector

    def register(self, name: str, collector_class: type[BaseCollector]) -> None:
        """Register a new collector class by name."""
        if not issubclass(collector_class, BaseCollector):
            raise TypeError(f"{collector_class.__name__} must be a subclass of BaseCollector")
        self._collectors[name] = collector_class
        logger.info("Registered collector '%s'", name)

    def unregister(self, name: str) -> None:
        """Unregister a collector by name."""
        if name in self._collectors:
            del self._collectors[name]
            logger.info("Unregistered collector '%s'", name)

    def get_collector_class(self, name: str) -> type[BaseCollector]:
        """Get the collector class for a given source name."""
        if name not in self._collectors:
            raise KeyError(f"Unknown collector: {name}")
        return self._collectors[name]

    def list_collectors(self) -> list[str]:
        """List all registered collector names."""
        return list(self._collectors.keys())


# Module-level singleton instance
registry = CollectorRegistry()