"""Tests for scripts/registry_refresh.py (the /issue-run issue registry update)."""

from __future__ import annotations

import json
import subprocess

import scripts.registry_refresh as rr

REPO = "o/r"
TODAY = "2026-12-04"
ROW1 = "| [#1](https://github.com/o/r/issues/1) | [P1] One | Bug | P1 | Blocked (owner action): x | — | — | — | 2026-12-01 |"
ROW2 = "| [#2](https://github.com/o/r/issues/2) | [P2] Two | Enhancement | P2 | Pending investigation | — | — | — | 2026-12-01 |"
ROW3 = "| [#3](https://github.com/o/r/issues/3) | [P3] Three | Bug | P3 | Investigating | plan | APPROVE | abc123 | 2026-12-02 |"
OLD_CLOSED = "| [#9](https://github.com/o/r/issues/9) | Nine | Closed by owner | — | — | 2026-11-30 |"

REGISTRY = f"""# Issue registry

Intro text.

Last refresh: 2026-12-02 — open issues on GitHub: 3, rows below: 3.

## Open issues

| Issue | Title | Class | Prio | Status | Plan | Red Team | Commit on main | Updated |
|---|---|---|---|---|---|---|---|---|
{ROW1}
{ROW2}
{ROW3}

## Recently closed

| Issue | Title | How it closed | PR | Commit | Date |
|---|---|---|---|---|---|
{OLD_CLOSED}
"""


def _issue(n, title="t", labels=()):
    return {"number": n, "title": title, "labels": [{"name": name} for name in labels]}


def _open_rows(text):
    section = text.split("## Open issues", 1)[1].split("## Recently closed", 1)[0]
    return [line for line in section.splitlines() if line.startswith("| [#")]


def _closed_rows(text):
    section = text.split("## Recently closed", 1)[1]
    return [line for line in section.splitlines() if line.startswith("| [#")]


def test_keeps_open_rows_verbatim():
    text, summary = rr.refresh(REGISTRY, [_issue(1), _issue(2), _issue(3)], TODAY, REPO)
    assert _open_rows(text) == [ROW1, ROW2, ROW3]
    assert summary == {"open": 3, "added": [], "closed": []}


def test_adds_new_issue_row():
    issues = [_issue(1), _issue(2), _issue(3), _issue(4, "[P3] Foo | bar", ["bug"])]
    text, summary = rr.refresh(REGISTRY, issues, TODAY, REPO)
    assert _open_rows(text)[-1] == (
        "| [#4](https://github.com/o/r/issues/4) | [P3] Foo \\| bar | Bug | P3 "
        "| Pending investigation | — | — | — | 2026-12-04 |"
    )
    assert summary["added"] == [4]


def test_new_row_class_and_prio_fallbacks():
    issues = [_issue(1), _issue(2), _issue(3), _issue(5, "No prefix", ["question"]), _issue(6, "x")]
    rows = _open_rows(rr.refresh(REGISTRY, issues, TODAY, REPO)[0])
    assert "| No prefix | Decision | — |" in rows[-2]
    assert "| x | — | — |" in rows[-1]


def test_moves_closed_issue():
    text, summary = rr.refresh(REGISTRY, [_issue(1), _issue(2)], TODAY, REPO)
    assert _open_rows(text) == [ROW1, ROW2]
    assert _closed_rows(text) == [
        "| [#3](https://github.com/o/r/issues/3) | [P3] Three | Closed on GitHub (detected 2026-12-04) "
        "| — | abc123 | 2026-12-04 |",
        OLD_CLOSED,
    ]
    assert summary["closed"] == [3]


def test_updates_last_refresh_line():
    text, _ = rr.refresh(REGISTRY, [_issue(1), _issue(2)], TODAY, REPO)
    assert "Last refresh: 2026-12-04 — open issues on GitHub: 2, rows below: 2." in text.splitlines()
    assert "Intro text." in text


def test_duplicate_rows_raise():
    with_dup = REGISTRY.replace(ROW2, ROW2 + "\n" + ROW2)
    try:
        rr.refresh(with_dup, [_issue(1), _issue(2), _issue(3)], TODAY, REPO)
    except ValueError as exc:
        assert "rows" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_main_reads_input_json_and_reports(tmp_path, capsys):
    registry = tmp_path / "reg.md"
    registry.write_text(REGISTRY, encoding="utf-8")
    data = tmp_path / "open.json"
    data.write_text(json.dumps([_issue(1), _issue(2), _issue(3), _issue(4, "Four")]), encoding="utf-8")
    code = rr.main(["--repo", REPO, "--registry", str(registry), "--input", str(data), "--today", TODAY])
    assert code == 0
    assert capsys.readouterr().out.strip() == "Registry: 4 open, +1 new, -0 closed"
    assert b"\r\n" not in registry.read_bytes()
    assert len(_open_rows(registry.read_text(encoding="utf-8"))) == 4


def test_main_refuses_truncated_issue_list(tmp_path, monkeypatch):
    registry = tmp_path / "reg.md"
    registry.write_text(REGISTRY, encoding="utf-8")
    monkeypatch.setattr(rr, "GH_LIMIT", 3)
    data = tmp_path / "open.json"
    data.write_text(json.dumps([_issue(1), _issue(2), _issue(3)]), encoding="utf-8")
    assert rr.main(["--registry", str(registry), "--input", str(data)]) == 1
    assert registry.read_text(encoding="utf-8") == REGISTRY


def test_main_gh_failure_exit_1(tmp_path, monkeypatch):
    registry = tmp_path / "reg.md"
    registry.write_text(REGISTRY, encoding="utf-8")

    def boom(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "gh")

    monkeypatch.setattr(rr.subprocess, "run", boom)
    assert rr.main(["--registry", str(registry)]) == 1
    assert registry.read_text(encoding="utf-8") == REGISTRY
