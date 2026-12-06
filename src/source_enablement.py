"""Is this source on? One answer for every consumer (Phase B B4-A, finding P-001; owner decision D1).

Before this module each consumer asked its own question, so a source could stop being scanned while
its stored offers were still re-injected, scored and listed in every run.

The rule, for every source: a source is on when its configuration provides it.

* an official source, and Indeed, when ``sources.yaml`` lists it as ``active``;
* HelloWork when ``sources.yaml`` lists it (its entry is kept ``active: false`` on purpose, because
  its own scanner collects it outside the pipeline).

Issue #344 (owner 2026-12-05/06, ADR 0037) removed the user's choice for the unofficial sources (plan
rule I1): no value stored in ``data/settings.json`` turns a configured source off. The expert opt-out
is the configuration: Indeed ``active: false``, or no ``hellowork`` entry.

Owner decision D1 (2026-11-14): while a source is off, its stored offers are hidden.
They are not re-injected into a run, not scored and not listed. Nothing is deleted, and an offer the
user saved or has in the application tracker (``jobs.application_status``) stays listed. Configuring
the source again brings the stored offers back.

Issue #253 (owner decisions 2026-11-16) extends this to every source and supersedes two earlier
clauses: every run carries forward the stored active offers of every source that is on
(:func:`enabled_sources`, ``src/pipeline/carryover.py``), not only the staged sources', so a
source that returns nothing no longer empties its part of the list (this replaces OQ-3's "replace
the list"); and an offer not collected for ``expire_after_days_unseen`` days expires, HelloWork
included (this replaces D1's "no age-based expiry for staged sources"). A source that is
off for any reason (inactive or missing in ``sources.yaml``, a removed type) has its stored
offers hidden by the same rule (:func:`disabled_sources`).


The temporary collection freeze (D7) was deleted (issue #344, ADR 0037): no other switch stops a
configured source.
"""


from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# The unofficial sources a user turns off in config/sources.yaml (README): they stay *known* when
# their entry is removed, so their stored offers are hidden (D1) instead of becoming "unknown".
CONFIG_OPT_OUT_SOURCES: tuple[str, ...] = ("hellowork", "indeed")


def settings_path_for(db_path: str | Path) -> Path:
    """The settings file that goes with a database: ``data/settings.json`` next to ``data/jobs.db``
    (the same convention as the pipeline's preflight and the API's ``app.state.settings_path``)."""
    return Path(db_path).parent / "settings.json"


def _sources_yaml_entry(config_dir: str | Path, source: str) -> dict | None:
    from src.discovery.registry import SourceRegistry

    path = Path(config_dir) / "sources.yaml"
    if not path.exists():
        return None
    try:
        entry = SourceRegistry(config_path=str(path)).get_source(source)
    except Exception as exc:  # noqa: BLE001 — reading the config must never raise here
        logger.warning("Source enablement: could not read %s: %s", path, exc)
        return None
    return entry if isinstance(entry, dict) else None


def source_configured(source: str, config_dir: str | Path) -> bool:
    """Whether the configuration provides ``source``: the whole rule (see the module docstring)."""
    entry = _sources_yaml_entry(config_dir, source)
    if entry is None:
        return False
    if source == "hellowork":
        return True  # listed is enough: its scanner reads the entry whatever ``active`` says
    return bool(entry.get("active", True))


def source_enabled(source: str, config_dir: str | Path, settings_path: str | Path | None) -> bool:
    """The single answer to "is ``source`` on", used by every consumer (see the module docstring).

    ``settings_path`` is no longer read (issue #344: no stored choice turns a source off); it is kept
    for one release so the call sites need no edit."""
    del settings_path
    return source_configured(source, config_dir)


def _known_sources(config_dir: str | Path) -> set[str]:
    """Every source name the configuration knows: the ``sources.yaml`` entries (retired types are
    set aside by the registry) plus :data:`CONFIG_OPT_OUT_SOURCES`, whatever their state."""
    from src.discovery.registry import SourceRegistry

    names = set(CONFIG_OPT_OUT_SOURCES)
    path = Path(config_dir) / "sources.yaml"
    if path.exists():
        try:
            names |= {str(e["name"]) for e in SourceRegistry(config_path=str(path)).all_sources}
        except Exception as exc:  # noqa: BLE001 — reading the config must never raise here
            logger.warning("Source enablement: could not read %s: %s", path, exc)
    return names


def _removed_type_sources(config_dir: str | Path) -> set[str]:
    """``sources.yaml`` entries of a type removed in 2.0 (``REMOVED_SOURCE_TYPES``): never on."""
    from src.collectors.registry import REMOVED_SOURCE_TYPES
    from src.discovery.registry import SourceRegistry

    path = Path(config_dir) / "sources.yaml"
    if not path.exists():
        return set()
    try:
        return {str(e["name"]) for e in SourceRegistry(config_path=str(path)).all_sources
                if e.get("type") in REMOVED_SOURCE_TYPES}
    except Exception:  # noqa: BLE001
        return set()


def enabled_sources(config_dir: str | Path, settings_path: str | Path | None) -> set[str]:
    """The sources that are on now (issue #253): their stored active offers are carried into every
    run. Stored offers carry the source's name (``jobs.source``)."""
    removed = _removed_type_sources(config_dir)
    return {s for s in _known_sources(config_dir) - removed if source_enabled(s, config_dir, settings_path)}


def disabled_sources(config_dir: str | Path, settings_path: str | Path | None) -> set[str]:
    """The sources that are off now, whatever the reason (issue #253): a known source that is not
    on (inactive in ``sources.yaml``, or an opt-out source whose entry is inactive or removed), a

    ``sources.yaml`` entry of a removed type, and the retired types (RemoteOK, Jobicy, We Work
    Remotely). Their stored offers are hidden from the lists, except saved or tracked ones. A name
    the configuration does not know at all is not counted: its offers are never carried into a run,
    so they reach no list but the saved and tracked views."""
    from src.discovery.registry import RETIRED_SOURCE_TYPES

    known = _known_sources(config_dir)
    return (known - enabled_sources(config_dir, settings_path)) | set(RETIRED_SOURCE_TYPES) \
        | _removed_type_sources(config_dir)
