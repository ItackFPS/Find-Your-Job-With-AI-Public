"""Test fixtures: the synthetic offer files under ``tests/fixtures/evaluation/datasets/`` and a frozen clock.

``load_jobs`` builds ``Job`` objects from a dataset folder's ``jobs.jsonl``, with a deterministic
``discovered_at`` (the manifest's ``as_of``) so no wall-clock value leaks into a test.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from src.models.job import Job


def as_of(dataset: Path) -> str:
    return str(json.loads((dataset / "manifest.json").read_text(encoding="utf-8"))["as_of"])


def load_jobs(dataset: Path) -> list[Job]:
    stamp = as_of(dataset)
    # split on "\n" only: str.splitlines() also breaks on U+2028/U+2029 inside descriptions
    rows = [json.loads(line) for line in (dataset / "jobs.jsonl").read_text(encoding="utf-8").split("\n")
            if line.strip()]
    return [Job(**{"discovered_at": stamp, **row}) for row in rows]


@contextmanager
def frozen_clock(now: datetime) -> Iterator[None]:
    """Freeze ``datetime.now()`` seen by ``src.pipeline.filter`` (its only user of now())."""
    import src.pipeline.filter as filter_mod

    original = filter_mod.datetime

    class _Frozen(original):  # type: ignore[misc, valid-type]
        @classmethod
        def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
            return now if tz is None else now.astimezone(tz)

    filter_mod.datetime = _Frozen  # type: ignore[misc]
    try:
        yield
    finally:
        filter_mod.datetime = original  # type: ignore[misc]
