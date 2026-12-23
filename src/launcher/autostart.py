"""Start with Windows: the per-user ``Run`` registry value earlier versions could set.

``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run`` held a value that started
the tray app with no window (``tray --window none``) at sign-in. Nothing sets
the value any more (issue #344, owner Q9); starting at sign-in is now a shortcut the user
creates (``shortcut --where startup``, issue #365). The tray removes this
installation's value at launch, and the uninstaller runs ``python -m src.launcher
autostart off``. Another copy's value is never touched.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "FindYourJobWithAI"


def command(root: Path) -> str:
    """The command line Windows runs at logon for the app installed in ``root``."""
    runtime = root / "runtime" / "pythonw.exe"
    python = runtime if runtime.is_file() else Path(sys.executable).with_name("pythonw.exe")
    return f'"{python}" -m src.launcher tray --window none'


class Autostart:
    """Read and remove the Run value. The registry functions are injectable for tests."""

    def __init__(self, root: Path,
                 read: Callable[[], str | None] | None = None,
                 delete: Callable[[], None] | None = None) -> None:
        self.root = root
        self._read = read or _read_value
        self._delete = delete or _delete_value

    @property
    def supported(self) -> bool:
        return sys.platform == "win32" and self.installed

    @property
    def installed(self) -> bool:
        """Only the installed app can start at sign-in.

        Windows runs the Run value from a working folder of its choosing; the
        installed runtime finds ``src`` through its ``._pth`` file, a source
        checkout's venv would not (and pythonw would fail silently).
        """
        return (self.root / "runtime" / "pythonw.exe").is_file()

    def enabled(self) -> bool:
        """True only when the value starts *this* installation (another copy's is not ours)."""
        try:
            return self._read() == command(self.root)
        except OSError:
            return False

    def disable(self) -> None:
        """Remove the value if it starts this installation; another copy's is left alone."""
        try:
            current = self._read()
        except OSError:
            return
        if current == command(self.root):
            self._delete()


def _read_value() -> str | None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, VALUE_NAME)
    except FileNotFoundError:
        return None
    return str(value)


def _delete_value() -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        pass
