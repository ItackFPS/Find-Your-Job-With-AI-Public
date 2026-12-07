"""The 1.x start-up task: removed once by the tray app (issue #344, owner Q14).

Version 1.x started its backend at sign-in with a Windows Task Scheduler task named
``FindYourJobWithAI_Backend`` (it ran a source checkout's ``scripts\\Start_backend.bat``).
2.x never starts with Windows, so the tray deletes that task. Only that exact name is ever
passed to ``schtasks``: no wildcard, folder or pattern, so no other task can match. No 2.x
version creates it, so any task by that name is a 1.x leftover of this app.

Standard library only, like the rest of the launcher. ``run`` and ``platform`` are
injectable so the tests never call the real ``schtasks``.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable

TASK_NAME = "FindYourJobWithAI_Backend"
SCHTASKS_TIMEOUT_S = 15
_OUTPUT_LIMIT = 200

Runner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    # The tray runs under pythonw: without CREATE_NO_WINDOW each call would flash a console.
    # schtasks writes the console (OEM) code page, not the ANSI one ``text=True`` assumes; a byte
    # that does not decode is replaced, so the outcome is still logged and the marker written.
    encoding = "oem" if sys.platform == "win32" else None
    return subprocess.run(  # noqa: S603 - fixed arguments, no shell
        args, capture_output=True, text=True, encoding=encoding, errors="replace",
        timeout=SCHTASKS_TIMEOUT_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _output(result: subprocess.CompletedProcess[str]) -> str:
    return f"{result.stdout or ''}{result.stderr or ''}".strip()[:_OUTPUT_LIMIT]


class LegacyStartupTask:
    def __init__(self, run: Runner | None = None, platform: str | None = None) -> None:
        self._run = run or _run
        self.platform = platform if platform is not None else sys.platform

    @property
    def supported(self) -> bool:
        """Windows only; a source checkout counts too (a 1.x user may run 2.x from one)."""
        return self.platform == "win32"

    def remove(self) -> tuple[bool, str]:
        """Delete the task. ``(True, "")`` when it was removed, ``(False, <schtasks output>)``
        when it does not exist (not an error). Raises RuntimeError when the delete fails, and
        lets ``FileNotFoundError`` / ``subprocess.TimeoutExpired`` through."""
        query = self._run(["schtasks", "/Query", "/TN", TASK_NAME])
        if query.returncode != 0:  # absent; a non-zero code works in any Windows language
            return False, _output(query)
        delete = self._run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
        if delete.returncode != 0:
            raise RuntimeError(f"schtasks /Delete failed ({delete.returncode}): {_output(delete)}")
        return True, ""
