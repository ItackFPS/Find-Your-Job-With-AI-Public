"""Data models for the generic scheduler."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ScheduleDefinition:
    """What should be scheduled for a given source."""

    id: str                     # e.g. "hellowork_daily"
    source_id: str              # matches handler registry key, e.g. "hellowork"
    label: str                  # human-readable
    enabled: bool
    startup_policy: str         # informational since issue #344: nothing reads it
    retry_max: int              # 0 = no retry on failure
    retry_delay_seconds: int    # seconds between retry attempts
    created_at: str             # ISO UTC
    updated_at: str             # ISO UTC

