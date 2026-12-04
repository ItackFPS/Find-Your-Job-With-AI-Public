"""Compare a pytest run with the known failures of this environment.

Used by /issue-run instead of re-running the whole suite on a base copy: the
tests that already fail here (model download blocked, CRLF hash fixtures...)
are listed once in ``docs/automation/known-failures/<env>.txt``.

    python scripts/compare_failures.py --run [-- extra pytest args]
    python scripts/compare_failures.py --junit result.xml
    python scripts/compare_failures.py --run --update   # (re)write the list

Prints exactly one line. Exit 0 = no new failure, 1 = new failures,
2 = no list for this environment or no pytest result.
"""

from __future__ import annotations

import argparse
import datetime
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

DEFAULT_KNOWN_DIR = Path("docs/automation/known-failures")


def parse_junit(path: Path) -> set[str]:
    """Ids ``<classname>::<name>`` of every test case with a failure or an error."""
    failed = set()
    for case in ET.parse(path).getroot().iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            failed.add(f"{case.get('classname', '')}::{case.get('name', '')}")
    return failed


def load_known(path: Path) -> set[str]:
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return {line for line in lines if line and not line.startswith("#")}


def compare(failed: set[str], known: set[str]) -> tuple[set[str], set[str]]:
    """Return ``(new failures, known failures that now pass)``."""
    return failed - known, known - failed


def default_env() -> str:
    return "windows" if sys.platform.startswith("win") else "linux"


def _run_pytest(junit: Path, extra: list[str]) -> None:
    argv = [sys.executable, "-m", "pytest", "-m", "not network", "-q",
            f"--junitxml={junit}", *extra]
    subprocess.run(argv, check=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--junit", type=Path, help="read an existing junit XML result")
    source.add_argument("--run", action="store_true", help="run pytest -m 'not network' first")
    parser.add_argument("--env", default=default_env())
    parser.add_argument("--known-dir", type=Path, default=DEFAULT_KNOWN_DIR)
    parser.add_argument("--update", action="store_true", help="write the failures as the known list")
    parser.add_argument("pytest_args", nargs="*", help="extra pytest arguments (after --)")
    args = parser.parse_args(argv)

    known_path = args.known_dir / f"{args.env}.txt"
    if not args.update and not known_path.is_file():
        print(f"NO BASELINE for {args.env}: run with --run --update on a clean origin/main")
        return 2

    with tempfile.TemporaryDirectory() as tmp:
        junit = args.junit
        if args.run:
            junit = Path(tmp) / "result.xml"
            _run_pytest(junit, args.pytest_args)
        if not junit.is_file():
            print("NO RESULT: pytest wrote no junit file")
            return 2
        failed = parse_junit(junit)

    if args.update:
        known_path.parent.mkdir(parents=True, exist_ok=True)
        header = f"# known failures, {args.env}, {datetime.date.today().isoformat()}\n"
        with open(known_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(header + "".join(f"{i}\n" for i in sorted(failed)))
        print(f"UPDATED {args.env}: {len(failed)} known failures")
        return 0

    known = load_known(known_path)
    new, now_passing = compare(failed, known)
    if new:
        print(f"NEW FAILURES ({len(new)}): {', '.join(sorted(new))}")
        return 1
    print(f"OK: no new failures ({len(known)} known, {len(now_passing)} now passing)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
