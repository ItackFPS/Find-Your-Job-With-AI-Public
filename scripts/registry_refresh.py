"""Refresh docs/automation/ISSUE_REGISTRY.md from the open issues on GitHub.

Used by /issue-run at session start and end instead of rebuilding the table by hand:

    python scripts/registry_refresh.py                 # calls gh issue list
    python scripts/registry_refresh.py --input open.json

Rows of issues that are still open are kept byte for byte (hand-written status,
plan and review notes survive). New open issues get a "Pending investigation"
row; rows of issues no longer open move to the top of "Recently closed".
The file is not written when the open-table row count would not equal the
number of open issues.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_REPO = "ItackFPS/Find-Your-Job-With-AI-Public"
DEFAULT_REGISTRY = Path("docs/automation/ISSUE_REGISTRY.md")
OPEN_HEADING = "## Open issues"
CLOSED_HEADING = "## Recently closed"
COMMIT_CELL = 7  # "Commit on main" column of the open table
GH_LIMIT = 300  # gh issue list --limit; a full page means the list may be truncated
_NUMBER = re.compile(r"\[#(\d+)\]")
_PRIO = re.compile(r"^\[(P[0-3])\]")
_CELL_SPLIT = re.compile(r"(?<!\\)\|")
_CLASSES = {"bug": "Bug", "enhancement": "Enhancement", "question": "Decision"}


def _is_row(line: str) -> bool:
    return line.startswith("| [#")


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in _CELL_SPLIT.split(row.strip())[1:-1]]


def _row_number(row: str) -> int:
    match = _NUMBER.search(_cells(row)[0])
    if not match:
        raise ValueError(f"row without an issue number: {row}")
    return int(match.group(1))


def _table_end(lines: list[str], heading: int) -> int:
    """Index just after the last table line (header, separator, rows) below ``heading``."""
    i = heading + 1
    while i < len(lines) and not lines[i].startswith("|"):
        i += 1
    while i < len(lines) and lines[i].startswith("|"):
        i += 1
    return i


def _separator(lines: list[str], heading: int) -> int:
    i = heading + 1
    while not lines[i].startswith("|---"):
        i += 1
    return i


def _new_row(issue: dict, today: str, repo: str) -> str:
    n, title = issue["number"], issue["title"]
    labels = [label["name"] for label in issue.get("labels", [])]
    cls = next((_CLASSES[name] for name in labels if name in _CLASSES), "—")
    prio_match = _PRIO.match(title)
    prio = prio_match.group(1) if prio_match else "—"
    safe_title = title.replace("|", "\\|")
    return (f"| [#{n}](https://github.com/{repo}/issues/{n}) | {safe_title} | {cls} | {prio} "
            f"| Pending investigation | — | — | — | {today} |")


def _closed_row(row: str, today: str) -> str:
    cells = _cells(row)
    commit = cells[COMMIT_CELL] if len(cells) > COMMIT_CELL else "—"
    return f"| {cells[0]} | {cells[1]} | Closed on GitHub (detected {today}) | — | {commit} | {today} |"


def refresh(text: str, open_issues: list[dict], today: str, repo: str) -> tuple[str, dict]:
    lines = text.split("\n")
    open_head = lines.index(OPEN_HEADING)
    open_numbers = {issue["number"] for issue in open_issues}

    open_end = _table_end(lines, open_head)
    rows = [(i, line) for i, line in enumerate(lines[open_head:open_end], open_head) if _is_row(line)]
    known = {_row_number(line) for _, line in rows}
    gone = [(i, line) for i, line in rows if _row_number(line) not in open_numbers]
    added = sorted((issue for issue in open_issues if issue["number"] not in known),
                   key=lambda issue: issue["number"])

    kept = len(rows) - len(gone)
    if kept + len(added) != len(open_issues):
        raise ValueError(f"open-table rows ({kept + len(added)}) != open issues ({len(open_issues)})")

    new_rows = [_new_row(issue, today, repo) for issue in added]
    lines[open_end:open_end] = new_rows
    for i, _ in reversed(gone):
        del lines[i]

    closed_rows = [_closed_row(line, today) for _, line in gone]
    if closed_rows:
        sep = _separator(lines, lines.index(CLOSED_HEADING))
        lines[sep + 1:sep + 1] = closed_rows

    n = len(open_issues)
    lines = [f"Last refresh: {today} — open issues on GitHub: {n}, rows below: {n}."
             if line.startswith("Last refresh:") else line for line in lines]
    summary = {"open": n, "added": [issue["number"] for issue in added],
               "closed": [_row_number(line) for _, line in gone]}
    return "\n".join(lines), summary


def _gh_open_issues(repo: str) -> list[dict]:
    result = subprocess.run(
        ["gh", "issue", "list", "--repo", repo, "--state", "open", "--limit", str(GH_LIMIT),
         "--json", "number,title,labels"],
        check=True, capture_output=True, text=True, encoding="utf-8",
    )
    return json.loads(result.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--input", type=Path, help="JSON from gh issue list (skips the gh call)")
    parser.add_argument("--today", default=datetime.date.today().isoformat())
    args = parser.parse_args(argv)

    try:
        if args.input:
            issues = json.loads(args.input.read_text(encoding="utf-8"))
        else:
            issues = _gh_open_issues(args.repo)
        if len(issues) >= GH_LIMIT:
            raise ValueError(f"{len(issues)} open issues reach the gh limit {GH_LIMIT}; "
                             "the list may be truncated — raise GH_LIMIT")
        text = args.registry.read_text(encoding="utf-8")
        new_text, summary = refresh(text, issues, args.today, args.repo)
    except (subprocess.CalledProcessError, OSError, ValueError) as exc:
        print(f"registry_refresh: {exc}", file=sys.stderr)
        return 1

    with open(args.registry, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new_text)
    print(f"Registry: {summary['open']} open, +{len(summary['added'])} new, "
          f"-{len(summary['closed'])} closed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
