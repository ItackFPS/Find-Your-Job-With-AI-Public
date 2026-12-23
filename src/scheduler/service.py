"""Scheduler service: dispatches on request (issue #344, owner Q9: "Manual searches only").

Architecture
------------
SchedulerService
  - Reads schedule_definitions from SQLite (seeded from config/schedules.yaml at start)
  - Starts nothing on its own: no background loop, no startup or daily run, no retry
  - Dispatches to registered SourceHandlers by source_id when asked:
      * trigger_manual / resume_source (the API, "Resume scans" in the tray);
      * adopt_pipeline_run (a search started with "Lancer la recherche" is recorded);
      * start_scans_with_search: when that search ends, the HelloWork scan starts
        (trigger "with_search", owner Q12 refined); a paused, interrupted or expired
        rate-limited checkpoint is continued by it (owner Q13);
      * the after-scan hook (a completed scan starts one follow-up search, issue #76).
        A follow-up search never starts another scan;
      * start_daily_scans (POST /api/scheduler/collect, asked by the tray app started at
        Windows sign-in, issue #365): the day's scan (trigger "daily"), with no search after
        it. Its offers wait in staging for the user's next search.
  - A user's search pauses a running scan, which continues once the search ended (#365)
  - Records every execution in schedule_executions (persistent across restarts)

Outcomes of an execution:
  completed    → the run finished.
  failed       → a genuine failure (exception, or the source did not complete for a
                 reason other than shutdown). Not retried: the user starts it again.
  interrupted  → stopped for backend shutdown, found still 'running' at startup, paused,
                 or stopped on a 429 (F6.4). Its checkpoint is kept; the next scan of
                 the source continues it.
  skipped      → the source was already running; nothing was dispatched.
  ``startup_policy`` in config/schedules.yaml is informational: no code reads it.

Concurrency
  - try_reserve_execution uses BEGIN IMMEDIATE (atomic across multiple processes).
  - handler.is_running() provides an in-process early-exit guard.
  - Each dispatch runs in a dedicated daemon thread, so callers never block.

Adding a new source
  1. Implement a SourceHandler (is_running / dispatch).
  2. Add an entry to config/schedules.yaml.
  3. Register the handler: SchedulerService(handlers={"my_source": MyHandler()}).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.scheduler.handlers import (  # noqa: F401  (re-exported: callers import them from here)
    PIPELINE_POLL_SECONDS,
    DispatchResult,
    HelloWorkHandler,
    PipelineHandler,
    SourceHandler,
    _flag,
    _marker,
    _scanner_dispatch,
)
from src.scheduler.storage import SchedulerStorage
from src.scheduler.models import ScheduleDefinition

logger = logging.getLogger(__name__)

# The handler key of the main pipeline (PipelineHandler); every other handler is a scan.
PIPELINE_SOURCE_ID = "pipeline"

# The day's scan (issue #365): its trigger, and how many times a day it may run to an end without
# bringing the day's offers (no network yet, a broken site) before it waits for a search.
DAILY_TRIGGER = "daily"
MAX_DAILY_ATTEMPTS = 3
# How long the scan that follows a search waits for the one the search paused to stop.
YIELD_WAIT_SECONDS = 60.0

# Sources whose scanner was removed (LinkedIn, owner decision 2026-11-24). A schedule an earlier
# release stored for one stays in the database (nothing is deleted); it has no handler, so it is
# never dispatched, and it is left out of the status the interface lists.
REMOVED_SCHEDULE_SOURCES: frozenset[str] = frozenset({"linkedin"})


# ---------------------------------------------------------------------------
# Scheduler service
# ---------------------------------------------------------------------------

class SchedulerService:
    """Manages scheduled source runs, persisting state in SQLite."""

    def __init__(
        self,
        db_path: str,
        config_dir: str,
        handlers: dict[str, SourceHandler],
        pipeline_runner: Any = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._db_path = db_path
        self._config_dir = config_dir
        self._handlers = handlers
        self._pipeline_runner = pipeline_runner
        self._now: Callable[[], datetime] = clock or (lambda: datetime.now(UTC))
        self._stop_event = threading.Event()
        self._dispatch_threads: list[threading.Thread] = []
        # "Pause scans" (the tray menu, POST /api/scheduler/pause; also an erase or a data cleanup):
        # running scans are asked to stop at their next checkpoint. In memory on purpose.
        self._paused = threading.Event()
        # The scans "Pause scans" itself paused: "Resume scans" resumes these only, never a scan
        # paused before (that one is continued by the scan that follows the next search, Q13).
        self._paused_by_pause_all: set[str] = set()
        # Held by pause_all() and by the chain's checks, so a scan is not chained in the instant
        # an erase or a cleanup pauses the scheduler (issue #344, F23).
        self._chain_lock = threading.Lock()

    def _open_storage(self) -> SchedulerStorage:
        return SchedulerStorage(self._db_path, clock=self._now)

    def join_dispatches(self, timeout: float | None = None) -> None:
        """Wait for dispatch threads started so far (used by tests and shutdown)."""
        for t in list(self._dispatch_threads):
            t.join(timeout)
        self._dispatch_threads = [t for t in self._dispatch_threads if t.is_alive()]

    # -- lifecycle ------------------------------------------------------------

    def start(self) -> None:
        """Initialize storage and recover stale executions. Dispatches nothing (issue #344)."""
        storage = self._open_storage()
        try:
            storage.init_db()
            schedules_path = Path(self._config_dir) / "schedules.yaml"
            storage.seed_from_yaml(schedules_path)
            recovered = storage.recover_stale_executions()
            if recovered:
                logger.info("Scheduler: recovered %d stale execution(s).", recovered)
        finally:
            storage.close()
        logger.info("Scheduler started (manual dispatch only).")

    def stop(self) -> None:
        """Signal shutdown (no new chained work starts). Returns immediately."""
        self._stop_event.set()

    # -- pause / resume (the tray's "Pause scans") ----------------------------

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    def pause_all(self) -> list[str]:
        """Mark the scheduler paused and ask every running scan to pause at its next
        checkpoint. Returns the sources asked to pause."""
        asked = []
        with self._chain_lock:
            self._paused.set()
            for source_id, handler in self._handlers.items():
                pause = getattr(handler, "request_pause", None)
                if callable(pause) and handler.is_running() and pause():
                    asked.append(source_id)
                    self._paused_by_pause_all.add(source_id)
        logger.info("Scheduler: paused (scans asked to pause: %s).", ", ".join(asked) or "none")
        return asked

    def resume_all(self) -> list[str]:
        """Clear the pause and resume, through its schedule (from its checkpoint), every scan
        that ``pause_all`` paused. Returns the sources resumed."""
        self._paused.clear()
        ours, self._paused_by_pause_all = self._paused_by_pause_all, set()
        resumed = []
        for source_id, handler in self._handlers.items():
            if source_id not in ours or not _flag(handler, "is_paused"):
                continue
            try:
                if self.resume_source(source_id) is not None:
                    resumed.append(source_id)
            except (RuntimeError, ValueError) as exc:
                logger.info("Scheduler: %s not resumed: %s", source_id, exc)
        logger.info("Scheduler: resumed (sources resumed: %s).", ", ".join(resumed) or "none")
        return resumed

    # -- status (for API) -----------------------------------------------------

    def get_status(self) -> dict[str, Any]:
        """Return a snapshot of all definitions and their last execution."""
        storage = self._open_storage()
        try:
            result = []
            for defn in storage.list_all_definitions():
                if defn.source_id in REMOVED_SCHEDULE_SOURCES:
                    continue
                handler = self._handlers.get(defn.source_id)
                result.append({
                    "id": defn.id,
                    "source_id": defn.source_id,
                    "label": defn.label,
                    "enabled": defn.enabled,
                    "startup_policy": defn.startup_policy,
                    "is_running": handler.is_running() if handler else False,
                    "last_execution": storage.get_last_execution(defn.id),
                })
            return {"schedules": result, "paused": self.paused}
        finally:
            storage.close()

    def resume_source(self, source_id: str) -> str | None:
        """Resume a (paused or interrupted) source through its schedule.

        Going through the schedule records the resumed scan as an execution
        (issue #81). The scanner itself resumes from its checkpoint. Returns None when the source has
        no enabled schedule (the caller then starts the scanner directly).
        Raises RuntimeError if the source is already running.
        """
        storage = self._open_storage()
        try:
            defn = next(
                (d for d in storage.get_enabled_definitions() if d.source_id == source_id),
                None,
            )
        finally:
            storage.close()
        if defn is None:
            return None
        return self.trigger_manual(defn.id, trigger="resume")

    def trigger_manual(self, definition_id: str, trigger: str = "manual") -> str | None:
        """Trigger an immediate run for a definition."""
        storage = self._open_storage()
        try:
            defn = storage.get_definition(definition_id)
            if defn is None:
                raise ValueError(f"No schedule definition with id={definition_id!r}")
            if not defn.enabled:
                raise ValueError(f"Schedule {definition_id!r} is disabled")
            handler = self._handlers.get(defn.source_id)
            if handler is None:
                raise ValueError(f"No handler registered for source_id={defn.source_id!r}")
            if handler.is_running():
                raise RuntimeError(f"Source {defn.source_id!r} is already running")

            # Numbered after today's (UTC) failed attempts (issue #68).
            failed_today, _last = storage.get_failed_attempts_since(
                definition_id, _utc_day_start(self._now())
            )
            exec_id = storage.try_reserve_execution(
                definition_id, trigger=trigger, no_completed_since=None,
                attempt=failed_today + 1,
            )
            if exec_id is None:
                raise RuntimeError("Another execution is already running for this definition")

            self._dispatch(defn, exec_id, handler,
                           recheck_paused=trigger in ("with_search", DAILY_TRIGGER),
                           search_after=trigger != DAILY_TRIGGER)
            return exec_id
        finally:
            storage.close()

    def start_scans_with_search(self) -> dict[str, str]:
        """Start every scan (every handler but the pipeline) after a user's search ended.

        Returns, per source, the execution id or why it was left alone: ``"scheduler_paused"``
        (the tray's "Pause scans", an erase or a data cleanup), ``"running"``,
        ``"rate_limited_until <iso>"`` (a cooldown still ahead), ``"done_today"`` (the day's scan
        is complete, issue #365) or ``"no_schedule"``. A paused, interrupted or rate-limited scan
        whose cooldown has passed is continued from its checkpoint by ``run_scan()`` itself
        (owner Q13). Never raises.
        """
        return self._start_scans("with_search")

    def start_daily_scans(self) -> dict[str, str]:
        """Start the day's scan of every source that has not had it (issue #365), with no search
        after it. Safe to ask repeatedly: returns, per source, the execution id or why nothing
        started. Besides the reasons of ``start_scans_with_search``: ``"search_running"``,
        ``"paused_today"`` (it waits for the next search, owner Q13, or the next day) and
        ``"attempts_exhausted"`` (``MAX_DAILY_ATTEMPTS``). Never raises."""
        return self._start_scans(DAILY_TRIGGER)

    def _start_scans(self, trigger: str) -> dict[str, str]:
        outcome: dict[str, str] = {}
        for source_id, handler in self._handlers.items():
            if source_id == PIPELINE_SOURCE_ID:
                continue
            try:
                with self._chain_lock:
                    outcome[source_id] = self._start_scan(source_id, handler, trigger)
            except (RuntimeError, ValueError) as exc:
                outcome[source_id] = str(exc)
            except Exception as exc:  # noqa: BLE001 — the chain must never fail a search
                logger.exception("Scheduler: could not start the %s scan (%s)", source_id, trigger)
                outcome[source_id] = str(exc)
        logger.info("Scheduler: scans started (%s): %s", trigger, outcome or "none")
        return outcome

    def _start_scan(self, source_id: str, handler: SourceHandler, trigger: str) -> str:
        daily = trigger == DAILY_TRIGGER
        if self._paused.is_set():
            return "scheduler_paused"
        if handler.is_running():
            return "running"
        if daily:
            search = self._handlers.get(PIPELINE_SOURCE_ID)
            if search is not None and search.is_running():
                return "search_running"
            if _flag(handler, "paused_today"):
                return "paused_today"
        until = _marker(handler, "rate_limited_until")
        if until is not None and _is_future(until, self._now()):
            return f"rate_limited_until {until}"
        if _flag(handler, "done_today"):
            return "done_today"
        storage = self._open_storage()
        try:
            defn = next(
                (d for d in storage.get_enabled_definitions() if d.source_id == source_id), None,
            )
            if defn is None:
                return "no_schedule"
            if daily and storage.count_finished_since(
                defn.id, DAILY_TRIGGER, _local_day_start(self._now())
            ) >= MAX_DAILY_ATTEMPTS:
                return "attempts_exhausted"
        finally:
            storage.close()
        exec_id = self.trigger_manual(defn.id, trigger=trigger)
        return exec_id or "not_started"

    def _yield_scans_to_search(self) -> None:
        """A user's search and a scan write to the same database: a running scan pauses at its
        next checkpoint. The scan chained after the search continues it (issue #365)."""
        for source_id, handler in self._handlers.items():
            pause = getattr(handler, "request_pause", None)
            if source_id != PIPELINE_SOURCE_ID and callable(pause) and handler.is_running() and pause():
                logger.info("Scheduler: %s scan paused for the user's search.", source_id)

    def _wait_for_pausing_scans(self) -> None:
        """Let a scan the search paused reach its checkpoint, so it can be continued."""
        deadline = time.monotonic() + YIELD_WAIT_SECONDS
        while time.monotonic() < deadline and any(
            _flag(handler, "pause_requested") for handler in self._handlers.values()
        ):
            if self._stop_event.wait(0.25):
                return

    def adopt_pipeline_run(self, run_id: str) -> str | None:
        """Record a pipeline run started outside the scheduler ("Lancer la recherche") as a
        manual execution of the pipeline schedule. Returns the execution id, or None when
        there is no enabled pipeline schedule or one of its executions is already running."""
        handler = self._handlers.get(PIPELINE_SOURCE_ID)
        wait = getattr(handler, "wait", None)
        if handler is None or not callable(wait):
            return None
        storage = self._open_storage()
        try:
            defn = next(
                (d for d in storage.get_enabled_definitions() if d.source_id == PIPELINE_SOURCE_ID),
                None,
            )
            if defn is None:
                logger.info("Scheduler: no enabled pipeline schedule; run %s not recorded and "
                            "no scan chained after it.", run_id)
                return None
            failed_today, _last = storage.get_failed_attempts_since(
                defn.id, _utc_day_start(self._now())
            )
            exec_id = storage.try_reserve_execution(
                defn.id, trigger="manual", no_completed_since=None, attempt=failed_today + 1,
            )
        finally:
            storage.close()
        if exec_id is None:
            return None
        self._yield_scans_to_search()
        self._dispatch(defn, exec_id, handler, work=lambda: wait(run_id), start_scans_after=True)
        return exec_id

    def _start_pipeline_after_scan(self) -> str | None:
        """Start the pipeline after a completed scan: through the pipeline schedule when
        one is enabled (the run is recorded, issue #76), else directly on the runner. Raises RuntimeError when a run is already in progress."""
        if PIPELINE_SOURCE_ID in self._handlers:
            storage = self._open_storage()
            try:
                defn = next(
                    (d for d in storage.get_enabled_definitions()
                     if d.source_id == PIPELINE_SOURCE_ID),
                    None,
                )
            finally:
                storage.close()
            if defn is not None:
                return self.trigger_manual(defn.id, trigger="after_scan")
        run_id: str = self._pipeline_runner.start_run()
        return run_id

    def _dispatch(
        self,
        defn: ScheduleDefinition,
        exec_id: str,
        handler: SourceHandler,
        work: Callable[[], DispatchResult] | None = None,
        *,
        start_scans_after: bool = False,
        recheck_paused: bool = False,
        search_after: bool = True,
    ) -> None:
        """Launch a daemon thread that runs handler.dispatch() and records the result.

        ``work`` replaces handler.dispatch() when the run was already started
        elsewhere (adopt_pipeline_run waits for it instead of starting one).
        ``start_scans_after``: once the outcome is recorded, whatever it is, start the scans
        (only a user's search adopted by adopt_pipeline_run sets it, issue #344).
        ``recheck_paused``: a scan chained after a search re-checks the pause right before it
        runs, and is recorded skipped if the scheduler was paused meanwhile (F23).
        ``search_after``: False for the day's scan, whose offers wait for the user's search (#365).

        When pipeline_runner is configured, a genuinely completed dispatch
        (result.completed and run_ref is not None) automatically triggers a
        pipeline run.  This is generic — it applies to every registered
        source handler, not just HelloWork.
        """
        def run() -> None:
            started_at = datetime.now(UTC)
            storage = self._open_storage()
            try:
                if recheck_paused:
                    with self._chain_lock:
                        paused = self._paused.is_set()
                    if paused:
                        storage.skip_execution(exec_id, reason="scheduler paused")
                        logger.info("Scheduler: %s skipped — scheduler paused.", defn.id)
                        return
                result = work() if work is not None else handler.dispatch()
                run_ref = result.run_ref
                duration = (datetime.now(UTC) - started_at).total_seconds()
                if result.completed:
                    storage.complete_execution(exec_id, run_ref=run_ref, duration=duration)
                    logger.info(
                        "Scheduler: %s completed in %.1fs (run_ref=%s).",
                        defn.id, duration, run_ref,
                    )
                elif run_ref is None:
                    # Nothing was run: the source was already busy (a race
                    # with a manual scan). Not a failure (issue #68).
                    storage.skip_execution(
                        exec_id, reason=f"{defn.source_id} was already running; nothing dispatched.",
                        duration=duration,
                    )
                    logger.info("Scheduler: %s skipped — source already running.", defn.id)
                elif result.rate_limited:
                    # Stopped on the source's 429, checkpoint kept: the scan that follows a
                    # search once its cooldown has passed continues it (F6.4, issue #344).
                    storage.interrupt_execution(
                        exec_id,
                        error=f"{defn.source_id} rate limited (HTTP 429); a later search continues it "
                              f"after its cooldown (run_ref={run_ref!r}).",
                        duration=duration,
                        run_ref=run_ref,
                    )
                    logger.warning("Scheduler: %s rate limited after %.1fs (run_ref=%s); a later "
                                   "search continues it after its cooldown.", defn.id, duration, run_ref)
                elif result.paused:
                    # Stopped at a checkpoint (pause): not a failure. The scan that follows
                    # the next search continues it (owner Q13), or "Resume scans".
                    storage.interrupt_execution(
                        exec_id,
                        error=f"{defn.source_id} paused by user (run_ref={run_ref!r}).",
                        duration=duration,
                        run_ref=run_ref,
                    )
                    logger.info(
                        "Scheduler: %s paused by user after %.1fs (run_ref=%s).",
                        defn.id, duration, run_ref,
                    )
                elif result.interrupted or self._stop_event.is_set():
                    # Stopped for backend shutdown, checkpoint kept: the scan that
                    # follows the next search continues it.
                    storage.interrupt_execution(
                        exec_id,
                        error=f"{defn.source_id} stopped for backend shutdown (run_ref={run_ref!r}).",
                        duration=duration,
                        run_ref=run_ref,
                    )
                    logger.info(
                        "Scheduler: %s interrupted by shutdown after %.1fs (run_ref=%s); "
                        "the next search's scan continues it.", defn.id, duration, run_ref,
                    )
                else:
                    # A genuine failure inside the source (see
                    # DispatchResult.completed): not retried; the user starts it again.
                    storage.fail_execution(
                        exec_id,
                        error=(
                            f"{defn.source_id} did not complete (run_ref={run_ref!r}); "
                            "see the source's own scan status/checkpoint for details."
                        ),
                        duration=duration,
                        run_ref=run_ref,
                    )
                    logger.warning(
                        "Scheduler: %s did not complete in %.1fs (run_ref=%s) -- "
                        "recorded as failed; not retried, the user starts it again.",
                        defn.id, duration, run_ref,
                    )

                # Auto-trigger the pipeline after any successful scan so jobs flow
                # through the full pipeline without manual intervention.  Only once
                # every registered scan handler is idle — the pipeline does its own
                # heavy writes to the same jobs.db file, and starting it while a
                # sibling scan (e.g. HelloWork) is still running caused sustained
                # "database is locked" contention for the rest of that scan.  When
                # a sibling is still busy, skip here: that sibling's own completion
                # will re-run this same check and trigger the pipeline then.
                other_handlers_busy = any(
                    other.is_running() for other in self._handlers.values() if other is not handler
                )
                if defn.source_id == PIPELINE_SOURCE_ID:
                    pass  # the pipeline itself never triggers another pipeline run
                elif not search_after:
                    pass  # the day's scan: its offers wait for the user's next search (#365)
                elif result.completed and run_ref is not None and self._pipeline_runner is not None and not other_handlers_busy:
                    if not self._pipeline_runner.is_running():
                        try:
                            pipeline_run_id = self._start_pipeline_after_scan()
                            logger.info(
                                "Scheduler: auto-triggered pipeline run %s after %s scan %s.",
                                pipeline_run_id, defn.source_id, run_ref,
                            )
                        except (RuntimeError, ValueError) as exc:
                            # ValueError: the pipeline schedule changed meanwhile. Never let
                            # it reach the handler below, which would mark this scan failed.
                            logger.debug(
                                "Scheduler: could not auto-trigger pipeline after %s scan %s: %s",
                                defn.source_id, run_ref, exc,
                            )
                    else:
                        logger.debug(
                            "Scheduler: pipeline already running; skipping auto-trigger "
                            "after %s scan %s.", defn.source_id, run_ref,
                        )
                elif other_handlers_busy:
                    logger.debug(
                        "Scheduler: another scan still running; skipping pipeline "
                        "auto-trigger after %s scan %s.", defn.source_id, run_ref,
                    )

            except Exception as exc:  # noqa: BLE001
                duration = (datetime.now(UTC) - started_at).total_seconds()
                logger.exception("Scheduler: %s failed after %.1fs: %s", defn.id, duration, exc)
                try:
                    if self._stop_event.is_set():
                        storage.interrupt_execution(exec_id, error=str(exc), duration=duration)
                    else:
                        storage.fail_execution(exec_id, error=str(exc), duration=duration)
                except Exception:  # noqa: BLE001
                    pass
            finally:
                storage.close()
            if start_scans_after and not self._stop_event.is_set():
                try:
                    self._wait_for_pausing_scans()
                    self.start_scans_with_search()
                except Exception:  # noqa: BLE001 — never raises; belt and braces
                    logger.exception("Scheduler: could not start the scans after %s", defn.id)
            elif start_scans_after:
                logger.info("Scheduler: shutting down; no scan started after %s.", defn.id)

        t = threading.Thread(
            target=run,
            daemon=True,
            name=f"scheduler-dispatch-{defn.id}",
        )
        self._dispatch_threads = [d for d in self._dispatch_threads if d.is_alive()] + [t]
        t.start()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_future(iso: str, now: datetime) -> bool:
    """Whether an ISO time is still ahead of *now*; an unparsable marker never blocks."""
    try:
        when = datetime.fromisoformat(iso)
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return when > now


def _local_day_start(now: datetime) -> datetime:
    """Midnight of the user's day containing *now*, in UTC (the stored times are UTC)."""
    return now.astimezone().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def _utc_day_start(now: datetime) -> datetime:
    """UTC midnight (00:00:00) of the day containing *now*."""
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
