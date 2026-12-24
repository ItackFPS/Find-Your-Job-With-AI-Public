"""The latest-score queries behind the offers list: same rows as the original query, without
reading the score rows of every past run."""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from src.storage.runs import RunStorage


@pytest.fixture
def make_storage(tmp_path: Path):
    opened: list[RunStorage] = []

    def make(name: str) -> RunStorage:
        rs = RunStorage(str(tmp_path / f"{name}.db"))
        rs.init_db()
        opened.append(rs)
        return rs

    yield make
    for rs in opened:
        rs.close()


def _add_run(rs: RunStorage, number: int, job_ids: list[str], status: str = "completed") -> str:
    run_id = f"run-{number}"
    started = (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=number)).isoformat()
    conn = rs._get_conn()
    conn.execute("INSERT INTO pipeline_runs (id, started_at, status) VALUES (?, ?, ?)", (run_id, started, status))
    rs.store_job_scores(run_id, [
        {"job_id": j, "final_score": number + n / 1000, "score_breakdown": {"run": number, "row": n}}
        for n, j in enumerate(job_ids)])
    return run_id


def _original_latest(rs: RunStorage, job_ids: list[str], completed_only: bool) -> dict[str, dict[str, Any]]:
    """The query as it was: every score row of the jobs, newest run first, first row kept."""
    out: dict[str, dict[str, Any]] = {}
    for row in rs._get_conn().execute(
            f"""SELECT js.*, pr.started_at AS run_started_at
                FROM job_scores js JOIN pipeline_runs pr ON js.run_id = pr.id
                WHERE js.job_id IN ({','.join('?' * len(job_ids))})
                {"AND pr.status = 'completed'" if completed_only else ""}
                ORDER BY pr.started_at DESC, js.rowid""", job_ids):
        d = dict(row)
        if d["job_id"] not in out:
            d["score_breakdown"] = json.loads(d.pop("score_breakdown_json"))
            out[d["job_id"]] = d
    return out


def _original_for_list(rs: RunStorage, job_ids: list[str], run_id: str | None) -> dict[str, dict[str, Any]]:
    out = _original_latest(rs, job_ids, completed_only=True)
    for row in rs._get_conn().execute(
            """SELECT js.*, pr.started_at AS run_started_at
               FROM job_scores js JOIN pipeline_runs pr ON js.run_id = pr.id
               WHERE js.run_id = ? ORDER BY js.rowid""", (run_id,)):
        d = dict(row)
        if d["job_id"] in job_ids:
            d["score_breakdown"] = json.loads(d.pop("score_breakdown_json"))
            out[d["job_id"]] = d
    return out


def _steps(rs: RunStorage, call) -> int:
    """How much work SQLite does in ``call`` (virtual machine steps, in tens): no clock involved."""
    count = 0

    def tick() -> int:
        nonlocal count
        count += 1
        return 0

    conn = rs._get_conn()
    conn.set_progress_handler(tick, 10)
    try:
        call()
    finally:
        conn.set_progress_handler(None, 10)
    return count


@pytest.mark.parametrize("seed", range(5))
def test_same_rows_as_the_original_query(make_storage, seed: int) -> None:
    rnd = random.Random(seed)
    rs = make_storage("same")
    jobs = [f"job-{i}" for i in range(40)]
    numbers = list(range(12))
    rnd.shuffle(numbers)  # rows are not stored in the order the runs started
    for number in numbers:
        scored = rnd.sample(jobs[:35], 20)  # the last five jobs are never scored
        status = rnd.choice(["completed", "completed", "failed", "running"])
        _add_run(rs, number, scored + scored[:2], status)  # two jobs have two rows in the run

    for asked in (jobs, rnd.sample(jobs, 7), jobs[:1], jobs[-5:]):
        for completed_only in (False, True):
            assert rs.get_latest_scores_for_jobs(asked, completed_only) == _original_latest(rs, asked, completed_only)
        for run_id in (*(f"run-{n}" for n in numbers), "unknown", None):
            assert rs.get_scores_for_list(asked, run_id) == _original_for_list(rs, asked, run_id)


def test_no_jobs_gives_no_scores(make_storage) -> None:
    rs = make_storage("none")
    assert rs.get_latest_scores_for_jobs([]) == {}
    assert rs.get_scores_for_list([], "run-1") == {}


def test_list_of_the_visible_run_costs_the_same_after_many_runs(make_storage) -> None:
    jobs = [f"job-{i}" for i in range(50)]
    steps = []
    for runs in (3, 60):
        rs = make_storage(f"runs-{runs}")
        for number in range(runs):
            last = _add_run(rs, number, jobs)
        steps.append(_steps(rs, lambda: rs.get_scores_for_list(jobs, last)))
    assert steps[1] < steps[0] * 1.5


def test_latest_scores_do_not_read_the_offers_not_asked_for(make_storage) -> None:
    jobs = [f"job-{i}" for i in range(10)]
    steps = []
    for others in (0, 300):
        rs = make_storage(f"others-{others}")
        for number in range(10):
            _add_run(rs, number, jobs + [f"other-{i}" for i in range(others)])
        steps.append(_steps(rs, lambda: rs.get_latest_scores_for_jobs(jobs, completed_only=True)))
    assert steps[1] < steps[0] * 1.5
