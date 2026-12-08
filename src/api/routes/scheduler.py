"""Scheduler status and control API routes.

GET  /api/scheduler/status          — current status of all schedules (+ source breakers)
POST /api/scheduler/pause           — pause running scans (the tray's "Pause scans"); nothing runs on its own (#344)
POST /api/scheduler/resume          — resume them
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/scheduler", tags=["scheduler"])


def _breaker_rows(db_path: str) -> list[dict[str, Any]]:
    """Every stored per-source circuit breaker (plan F6.1), with ``paused`` computed for now."""
    from src.pipeline import circuit_breaker

    now = datetime.now(UTC)
    rows = []
    for state in sorted(circuit_breaker.load_states(db_path).values(), key=lambda s: s.source):
        row = state.to_row()
        row["paused"] = state.is_paused(now)
        rows.append(row)
    return rows


@router.get("/status")
def get_scheduler_status(request: Request) -> dict[str, Any]:
    """Return the current status of the scheduler and all defined schedules."""
    scheduler = getattr(request.app.state, "scheduler", None)
    if scheduler is None:
        status: dict[str, Any] = {"schedules": [], "note": "Scheduler not initialized"}
    else:
        status = scheduler.get_status()
    status["source_breakers"] = _breaker_rows(request.app.state.db_path)
    return status


@router.post("/pause")
def pause_scheduler(request: Request) -> dict[str, Any]:
    """Mark the scheduler paused; running scans stop at their next checkpoint."""
    scheduler = getattr(request.app.state, "scheduler", None)
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler not available")
    return {"paused": True, "pausing": scheduler.pause_all()}


@router.post("/resume")
def resume_scheduler(request: Request) -> dict[str, Any]:
    """Clear the pause; the scans it paused resume from their checkpoint."""
    scheduler = getattr(request.app.state, "scheduler", None)
    if scheduler is None:
        raise HTTPException(status_code=503, detail="Scheduler not available")
    return {"paused": False, "resumed": scheduler.resume_all()}
