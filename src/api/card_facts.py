"""Facts an offer card shows: distance from home, place and remote mode.

They come from ``location_distance.assess``, the assessment the hard filter, the score and the
explanation already share, so the card cannot disagree with them. Display only.
"""

from __future__ import annotations

import logging
from typing import Any

from src.models.job import Job
from src.pipeline.location_distance import assess, is_approximate, remote_label

logger = logging.getLogger(__name__)


def card_facts(job: Job, cfg: dict[str, Any] | None) -> dict[str, Any]:
    """The facts of one offer, for the ``JobDetailOut`` fields of the same names. All empty without
    a saved home (``cfg`` None) or when the offer cannot be assessed: the list still loads."""
    facts: dict[str, Any] = {
        "distance_km": None, "distance_approximate": False, "place_name": None, "remote_kind": None}
    if cfg is None:
        return facts
    try:
        a = assess(job, cfg)
    except Exception as exc:  # noqa: BLE001 — a card without its facts beats no list
        logger.warning("Location facts unavailable for %s: %s", job.id, type(exc).__name__)
        return facts
    facts["remote_kind"] = remote_label(job, a)
    if a.place is not None:
        facts["place_name"] = a.place.name
    if a.road_km is not None:
        facts["distance_km"] = round(a.road_km)
        facts["distance_approximate"] = is_approximate(a, cfg)
    return facts
