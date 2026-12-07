"""Application settings that are not part of the job-search profile (update plan F2.4).

Stored in ``data/settings.json`` (never in ``config/profile.yaml``: the profile is what searches are
built from, and changing it creates a new strategy version). Today it holds the desktop
notification categories the user opted into; the tray app reads them through
``GET /api/settings/notifications`` before each Windows notification.

It no longer holds a choice for the *unofficial* sources (Indeed, HelloWork): issue #344 (owner
2026-12-05/06, ADR 0037) made every configured source collected. The ``unofficial_sources*`` keys an
older install wrote stay in the file, unread.

It no longer holds the background collection either: issue #344 (owner Q9, "Manual searches only")
removed every automatic run, so the ``background`` key (``enabled``, ``daily_time``) an older
install wrote stays in the file, unread.

Categories (default on: the two a user would not want to miss):

=================  =======  ==========================================================================
category           default  fires when
=================  =======  ==========================================================================
strong_matches     on       a search finishes with offers in a "strong" tier or better
search_failed      on       a search (pipeline run) or a HelloWork scan fails
source_paused      off      a HelloWork scan pauses, or stops on a rate limit
saved_expiring     off      an offer you saved expires tomorrow — not available yet: offers carry no
                            saved flag or expiry date. TODO(F6.6): fire it once saved offers and their
                            closing dates are stored.
=================  =======  ==========================================================================
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

NOTIFICATION_DEFAULTS: dict[str, bool] = {
    "strong_matches": True,
    "search_failed": True,
    "source_paused": False,
    "saved_expiring": False,
}
# Categories the app can actually fire today (the UI shows the others as "coming").
NOTIFICATION_AVAILABLE: dict[str, bool] = {
    "strong_matches": True,
    "search_failed": True,
    "source_paused": True,
    "saved_expiring": False,  # TODO(F6.6)
}

# The first-run setup's last step (frontend/src/pages/Onboarding.tsx: welcome, profile, done).
# Issue #344 removed the Sources and Rapprochement steps, then the daily-search step (owner Q9): a step
# stored by an older setup reads as this last step (see onboarding_state).
ONBOARDING_MAX_STEP = 2

_lock = threading.Lock()


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def notification_settings(path: Path) -> dict[str, bool]:
    """Every category with its current value: the stored choice, else the default. A missing or
    unreadable file, or a stored value that is not a boolean, reads as the default."""
    stored = _read(path).get("notifications")
    stored = stored if isinstance(stored, dict) else {}
    return {name: stored[name] if isinstance(stored.get(name), bool) else default
            for name, default in NOTIFICATION_DEFAULTS.items()}


def update_notification_settings(path: Path, changes: Mapping[str, Any]) -> dict[str, bool]:
    """Apply ``changes`` (category -> bool) and return every category. Raises ValueError for an
    unknown category or a non-boolean value; nothing is written then. Other settings in the file
    are kept."""
    unknown = sorted(set(changes) - set(NOTIFICATION_DEFAULTS))
    if unknown:
        raise ValueError(f"unknown notification categories: {', '.join(unknown)}")
    bad = sorted(name for name, value in changes.items() if not isinstance(value, bool))
    if bad:
        raise ValueError(f"notification categories take true or false: {', '.join(bad)}")
    with _lock:
        data = _read(path)
        merged = {**notification_settings(path), **changes}
        data["notifications"] = merged
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)
    return merged


def onboarding_state(path: Path | None, profile_saved: bool) -> dict[str, Any]:
    """The first-run setup: ``{"started", "step", "completed", "profile_saved"}``. Once begun, its
    stored state decides. Before that, an install with a saved profile counts as set up (an
    upgraded install is not sent through a setup it does not need)."""
    stored = _read(path).get("onboarding") if path is not None else None
    if not isinstance(stored, dict):
        return {"started": False, "step": 0, "completed": profile_saved, "profile_saved": profile_saved}
    step = stored.get("step")
    if not isinstance(step, int) or isinstance(step, bool) or step < 0:
        step = 0
    return {
        "started": True,
        # A step above the last one (stored by the six-step setup before #344) is clamped to the last.
        "step": min(step, ONBOARDING_MAX_STEP),
        "completed": stored.get("completed") is True,
        "profile_saved": profile_saved,
    }


def update_onboarding(path: Path, changes: Mapping[str, Any], profile_saved: bool = False) -> dict[str, Any]:
    """Apply ``changes`` (``step``: int, ``completed``: bool) and return the state. Raises
    ValueError for an unknown key or an invalid value; nothing is written then. With nothing stored
    yet, ``completed`` starts from the derived state (``profile_saved``): opening the setup on an
    install already set up records its step without marking the setup unfinished (issue #345)."""
    unknown = sorted(set(changes) - {"step", "completed"})
    if unknown:
        raise ValueError(f"unknown onboarding settings: {', '.join(unknown)}")
    if "completed" in changes and not isinstance(changes["completed"], bool):
        raise ValueError("completed takes true or false")
    if "step" in changes:
        step = changes["step"]
        if not isinstance(step, int) or isinstance(step, bool) or not 0 <= step <= ONBOARDING_MAX_STEP:
            raise ValueError(f"step takes a number from 0 to {ONBOARDING_MAX_STEP}")
    with _lock:
        data = _read(path)
        stored = data.get("onboarding")
        merged = {"step": 0, "completed": profile_saved, **(stored if isinstance(stored, dict) else {}), **changes}
        data["onboarding"] = merged
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)
    return onboarding_state(path, profile_saved)
