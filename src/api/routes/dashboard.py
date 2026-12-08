"""Dashboard API route.

GET /api/dashboard — aggregated stats for the latest pipeline run.
POST /api/dashboard/erase-activity — clear every application status and reopen every offer the
    user reported as no longer available: {"application_statuses": 3, "reports": 1}
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from src.api.routes.pipeline import _row_to_run_out
from src.api.schemas import DashboardOut
from src.storage.runs import RunStorage
from src.storage.sqlite import Storage

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
def get_dashboard(request: Request) -> DashboardOut:
    runner = request.app.state.runner
    db_path = request.app.state.db_path

    rs = RunStorage(db_path=db_path)
    rs.init_db()
    s = Storage(db_path=db_path)
    s.init_db()

    try:
        latest_run_row = rs.get_latest_completed_run()
        latest_run_out = _row_to_run_out(latest_run_row) if latest_run_row else None
        visible_row = rs.get_latest_visible_run()
        visible_out = _row_to_run_out(visible_row) if visible_row else None
        total_jobs = s.count_jobs()
    finally:
        rs.close()
        s.close()

    # Issue #253: the number the main list shows, computed by the list itself.
    from src.api.routes.jobs import _all_listed

    listed_total = len(_all_listed(request))
    # Issue #283: read the run state last, after the listing, so a run that ends while the list is
    # counted is not reported as still running until the next poll.
    is_running = runner.is_running()
    current_run_id = runner.current_run_id()
    return DashboardOut(
        latest_run=latest_run_out,
        visible_run=visible_out,
        listed_total=listed_total,
        total_jobs_in_db=total_jobs,
        is_running=is_running,
        current_run_id=current_run_id,
    )


@router.post("/erase-activity")
def erase_activity(request: Request) -> dict[str, int]:
    """"Effacer mon activité" (owner decision 2026-12-08). 409 while a cleanup rewrites the database."""
    from src.api.routes.settings import refuse_while_cleaning

    refuse_while_cleaning()
    s = Storage(db_path=request.app.state.db_path)
    s.init_db()
    try:
        return s.erase_activity()
    finally:
        s.close()
