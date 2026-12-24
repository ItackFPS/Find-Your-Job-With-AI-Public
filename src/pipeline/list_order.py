"""The order of the Offres list: the stored score, less a penalty for old offers (ADR 0040).

Applied when the list is read. It never changes a score, a tier or which offers are listed.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, fields
from datetime import UTC, date, datetime
from pathlib import Path

import yaml

from src.models.job import Job
from src.pipeline.filter import freshness_reference

logger = logging.getLogger(__name__)

_MAX_DAYS = 36_500   # no useful setting is longer than a century


@dataclass(frozen=True)
class ListOrderConfig:
    """``list_order`` in ``config/scoring.yaml``: no penalty up to ``free_days``, then an even rise
    to ``max_penalty`` (on the 0–1 score) at ``full_days``."""

    free_days: int = 3
    full_days: int = 30
    max_penalty: float = 0.10


def load_list_order_config(config_dir: Path) -> ListOrderConfig:
    """The settings, or the defaults when the file or the section is missing or unusable."""
    path = config_dir / "scoring.yaml"
    try:
        section = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("list_order")
    except FileNotFoundError:
        return ListOrderConfig()
    except (OSError, ValueError, yaml.YAMLError, AttributeError) as exc:
        logger.warning("%s could not be read (%s): the list uses the default order settings", path, exc)
        return ListOrderConfig()
    if section is None:
        return ListOrderConfig()
    if isinstance(section, dict):
        values = {f.name: section.get(f.name, f.default) for f in fields(ListOrderConfig)}
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values.values()):
            cfg = ListOrderConfig(**values)
            if 0 <= cfg.free_days < cfg.full_days <= _MAX_DAYS and 0 <= cfg.max_penalty <= 1:   # False for NaN
                return cfg
    logger.warning("list_order in %s is not usable: the list uses the default order settings", path)
    return ListOrderConfig()


def age_penalty(age_days: float | None, cfg: ListOrderConfig) -> float:
    """What an offer of this age loses in the order; nothing when its age is unknown."""
    if age_days is None or age_days <= cfg.free_days:
        return 0.0
    return cfg.max_penalty * min(1.0, (age_days - cfg.free_days) / (cfg.full_days - cfg.free_days))


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


def _age_days(job: Job, today: date) -> int | None:
    """Whole UTC calendar days, so that the order cannot move between two pages on the same day."""
    dated = job.model_copy(update={"published_at": _utc(job.published_at), "first_seen_at": _utc(job.first_seen_at)})
    reference, _ = freshness_reference(dated)
    return None if reference is None else (today - reference.astimezone(UTC).date()).days


def order_jobs(jobs: list[Job], scores: dict[str, float], today: date, cfg: ListOrderConfig) -> list[Job]:
    """``jobs`` by score less age penalty, best first. Equal offers keep their order; an offer
    without a score goes last. ``today``: the UTC date."""
    def rank(job: Job) -> float:
        score = scores.get(job.id)
        # Rounded: 0.80 − 0.10 must equal 0.70.
        return math.inf if score is None else -round(score - age_penalty(_age_days(job, today), cfg), 6)

    return sorted(jobs, key=rank)
