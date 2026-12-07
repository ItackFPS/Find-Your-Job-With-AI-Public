"""Privacy actions API (ADR 0015).

GET  /api/privacy/erase           — the latest erasure job (state, counts, checks; no content)
POST /api/privacy/erase           — {"confirm": true, "keep_tracker": bool}; calibration answers are always kept
POST /api/privacy/erase/retry     — resume a BLOCKED erasure from its last completed step
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from src.privacy import erasure

logger = logging.getLogger(__name__)
QUIESCE_TIMEOUT_S = 600.0
_erase_lock = threading.Lock()

router = APIRouter(prefix="/api/privacy", tags=["privacy"])


# -- Erase my activity (ADR 0015) ----------------------------------------------------------------

class EraseIn(BaseModel):
    confirm: bool = False
    # Owner decision D6: a default erase keeps the tracker. Issue #344 (owner Q5): calibration answers are
    # always kept; an ``erase_calibration`` an older client sends is ignored, like any unknown field.
    keep_tracker: bool = True
    purge_lab: bool = False
    confirm_lab: bool = False         # the lab purge is confirmed separately (ADR 0015)


def _quiesce(app: Any) -> None:
    """Pause the scheduler (asks running scans to pause) and wait until no pipeline run is active."""
    scheduler = getattr(app.state, "scheduler", None)
    if scheduler is not None:
        scheduler.pause_all()
    runner = getattr(app.state, "runner", None)
    deadline = time.monotonic() + QUIESCE_TIMEOUT_S
    while runner is not None and runner.is_running():
        if time.monotonic() > deadline:
            raise erasure.Blocked("pipeline_busy: a search run did not stop; retry when it ends")
        time.sleep(0.5)


def _run_erasure(app: Any) -> None:
    if not _erase_lock.acquire(blocking=False):
        return
    try:
        st = erasure.run(app.state.db_path, quiesce=lambda: _quiesce(app))
        if st and st.get("state") == "COMPLETE":
            scheduler = getattr(app.state, "scheduler", None)
            if scheduler is not None:
                scheduler.resume_all()
    except Exception:  # noqa: BLE001 — logged; the job stays pending and can be retried
        logger.exception("Erasure run failed")
    finally:
        _erase_lock.release()


def _start(request: Request) -> None:
    if getattr(request.app.state, "erasure_sync", False):   # tests: run in the request
        _run_erasure(request.app)
        return
    threading.Thread(target=_run_erasure, args=(request.app,), daemon=True, name="erasure").start()


def _status_out(db: str) -> dict[str, Any]:
    st = erasure.status(db) or {"state": None, "pending": erasure.pending(db)}
    st["running"] = _erase_lock.locked()
    st["lab_present"] = erasure.lab_present(db)
    return st


@router.get("/erase")
def get_erasure(request: Request) -> dict[str, Any]:
    return _status_out(request.app.state.db_path)


@router.post("/erase", status_code=202)
def erase_activity(body: EraseIn, request: Request) -> dict[str, Any]:
    if not body.confirm or (body.purge_lab and not body.confirm_lab):
        raise HTTPException(status_code=400, detail="confirm_required")
    db = request.app.state.db_path
    if erasure.pending(db):
        raise HTTPException(status_code=409, detail="erasure_pending")
    erasure.request(db, erasure.Scope(keep_tracker=body.keep_tracker, purge_lab=body.purge_lab))
    _start(request)
    return _status_out(db)


@router.post("/erase/retry", status_code=202)
def retry_erasure(request: Request) -> dict[str, Any]:
    db = request.app.state.db_path
    if not erasure.pending(db):
        raise HTTPException(status_code=409, detail="no_pending_erasure")
    _start(request)
    return _status_out(db)
