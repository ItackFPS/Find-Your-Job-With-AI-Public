"""F6.4: a 429 pauses a background scan, it resumes after a cooldown, with no burst after.

Fake scrapers and HTTP answers only; temporary databases; no real wait (the scanners'
waits are recorded instead of slept).
"""

from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from src.scan_control import (
    STATE_RATE_LIMITED,
    AdaptivePacer,
    cooling_until,
    interrupted_checkpoint_id,
    rate_limit_cooldown,
    scan_state,
)

# -- cooldown and pacer -----------------------------------------------------------------------


def test_cooldown_doubles_from_one_hour_up_to_a_day():
    assert [rate_limit_cooldown(n) for n in (1, 2, 3, 5, 6, 9)] == [
        timedelta(hours=h) for h in (1, 2, 4, 16, 24, 24)]


def test_pacer_resumes_slowly_and_settles_back_to_base():
    pacer = AdaptivePacer(10.0, resumed=True, jitter=0.0)
    delays = []
    for _ in range(25):
        delays.append(pacer.delay())
        pacer.on_success()
    assert delays[0] == 20.0 and delays == sorted(delays, reverse=True)
    assert delays[-1] == pytest.approx(10.0, abs=0.2)
    pacer.penalize()
    assert pacer.delay() == pytest.approx(20.0, abs=0.4)
    for _ in range(10):
        pacer.penalize()
    assert pacer.delay() == 80.0                                     # capped at 8 x base


def test_pacer_jitter_never_goes_below_the_delay():
    pacer = AdaptivePacer(10.0, rng=random.Random(1))
    assert all(10.0 <= pacer.delay() <= 11.0 for _ in range(50))


def test_rate_limited_checkpoint_waits_out_its_cooldown():
    now = datetime(2026, 10, 26, 12, tzinfo=UTC)
    cp = {"scan_id": "s", "updated_at": "t", "state": STATE_RATE_LIMITED,
          "resume_after": (now + timedelta(hours=1)).isoformat()}
    assert cooling_until(cp, now) is not None and interrupted_checkpoint_id(cp, now) is None
    later = now + timedelta(hours=1, seconds=1)
    assert cooling_until(cp, later) is None and interrupted_checkpoint_id(cp, later) == "s|t"
    assert scan_state(False, False, cp) == STATE_RATE_LIMITED


# -- HelloWork --------------------------------------------------------------------------------


class _Resp:
    def __init__(self, status: int, text: str = "") -> None:
        self.status_code = status
        self.text = text
        self.content = text.encode()
        self.headers: dict[str, str] = {}
        self.url = "https://www.hellowork.com/x"

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_hellowork_collector_stops_on_the_first_429_without_retrying(monkeypatch):
    from src.collectors import hellowork as hw
    from src.collectors.base import BaseCollector

    calls: list[str] = []
    monkeypatch.setattr(hw.httpx, "get", lambda url, **kw: calls.append(url) or _Resp(429))
    monkeypatch.setattr(BaseCollector, "robots_check", lambda self, url: True)
    monkeypatch.setattr(BaseCollector, "_sleep", staticmethod(lambda s: None))
    monkeypatch.setattr(hw.HelloWorkCollector, "honours_robots", property(lambda self: False))
    collector = hw.HelloWorkCollector({"metier_slugs": ["developpeur", "data-analyst"]})
    collector.stop_on_rate_limit = True
    done: list[str] = []
    result = collector.collect(on_slug_done=lambda slug, jobs: done.append(slug))
    assert len(calls) == 1 and done == [] and result.jobs == []
    assert collector.rate_limited and "429" in collector.rate_limited


def test_hellowork_scanner_records_the_cooldown(tmp_path, monkeypatch):
    from src.collectors.base import CollectorResult
    from src.collectors.hellowork import HelloWorkCollector
    from src.hellowork.scanner import HelloWorkScanner
    from src.hellowork.staging import HelloWorkStagingStorage

    staging = HelloWorkStagingStorage(db_path=str(tmp_path / "jobs.db"))
    staging.init_db()
    seen: dict[str, Any] = {}

    def collect(self, on_slug_done=None, skip_slugs=None, shutdown_event=None):
        seen.update(stop=self.stop_on_rate_limit, pacer=self.pacer)
        on_slug_done("developpeur", [])
        self.rate_limited = "HTTP 429 from https://www.hellowork.com"
        return CollectorResult(source_name="hellowork", jobs=[], errors=[])

    monkeypatch.setattr(HelloWorkCollector, "collect", collect)
    scanner = HelloWorkScanner(staging=staging, config={"metier_slugs": ["developpeur", "data-analyst"]})
    scan_id = scanner.run_scan()
    assert seen["stop"] is True and seen["pacer"] is not None and seen["pacer"].current == seen["pacer"].base
    cp = staging.get_scan_checkpoint()
    assert scanner.last_scan_rate_limited() and cp["state"] == "rate_limited"
    assert cp["completed_slugs_json"] == '["developpeur"]' and scanner.rate_limited_until() is not None
    assert staging.get_scan_run(scan_id)["status"] == "interrupted"
    # after the cooldown the resumed collector starts slower
    staging._get_conn().execute("UPDATE hellowork_scan_checkpoint SET resume_after = ?",
                                ((datetime.now(UTC) - timedelta(seconds=1)).isoformat(),))
    staging._get_conn().commit()
    scanner.run_scan()
    assert seen["pacer"].current == 2 * seen["pacer"].base
    staging.close()


# -- scheduler --------------------------------------------------------------------------------


class _Handler:
    def __init__(self) -> None:
        self.until: str | None = None
        self.calls = 0

    def is_running(self) -> bool:
        return False

    def rate_limited_until(self) -> str | None:
        return self.until

    def dispatch(self):
        from src.scheduler.service import DispatchResult

        self.calls += 1
        return DispatchResult(run_ref=str(uuid.uuid4()), completed=False, rate_limited=True)


def test_scheduler_waits_out_the_cooldown_and_counts_no_failure(tmp_path):
    from src.scheduler.service import SchedulerService
    from src.scheduler.storage import SchedulerStorage

    db = str(tmp_path / "sched.db")
    storage = SchedulerStorage(db)
    storage.init_db()
    storage.upsert_definition({"id": "hw_daily", "source_id": "hellowork", "label": "HelloWork", "enabled": True,
                               "startup_policy": "when_opted_in", "retry_max": 0, "retry_delay_seconds": 300})
    storage.close()
    handler = _Handler()
    svc = SchedulerService(db_path=db, config_dir=str(tmp_path), handlers={"hellowork": handler})

    svc._tick()
    svc.join_dispatches(timeout=5)
    assert handler.calls == 1
    storage = SchedulerStorage(db)
    assert [e["status"] for e in storage.list_executions("hw_daily")] == ["interrupted"]
    storage.close()

    handler.until = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    for _ in range(3):
        svc._tick()
    svc.join_dispatches(timeout=5)
    assert handler.calls == 1                                         # cooling down: nothing sent

    handler.until = None                                               # cooldown over
    svc._tick()
    svc.join_dispatches(timeout=5)
    assert handler.calls == 2


def test_a_former_when_opted_in_schedule_runs_without_a_choice(tmp_path):
    """Issue #344 (owner 2026-12-05: unofficial sources "always on"): a stored ``when_opted_in``
    definition reads as ``run_once_per_day``; no user choice is asked for."""
    from src.scheduler.service import SchedulerService
    from src.scheduler.storage import SchedulerStorage

    db = str(tmp_path / "sched.db")
    storage = SchedulerStorage(db)
    storage.init_db()
    storage.upsert_definition({"id": "hw_daily", "source_id": "hellowork", "label": "HelloWork", "enabled": True,
                               "startup_policy": "when_opted_in", "retry_max": 0, "retry_delay_seconds": 300})
    storage.close()
    handler = _Handler()
    svc = SchedulerService(db_path=db, config_dir=str(tmp_path), handlers={"hellowork": handler})
    svc._tick(is_startup=True)
    svc.join_dispatches(timeout=5)
    assert handler.calls == 1


def test_startup_records_no_observed_choice(isolated_app, tmp_path):
    """The lifespan no longer writes an observed choice (issue #344) into the app's own settings
    (a temp file here, never the checkout's data/settings.json)."""
    import json

    from fastapi.testclient import TestClient

    with TestClient(isolated_app):
        pass
    path = tmp_path / "settings.json"
    stored = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    assert "unofficial_sources_observed_at" not in stored
    assert "unofficial_sources" not in stored
