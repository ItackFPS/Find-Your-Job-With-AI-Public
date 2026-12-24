"""The notification-area app: start-up entries removed at launch (issue #344), run
notifications, tray actions, backend restart (update plan F2). No real tray icon, registry
or ``schtasks`` is touched."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.launcher import core, run
from src.launcher.autostart import Autostart, command
from src.launcher.core import Backend
from src.launcher.legacy_task import TASK_NAME, LegacyStartupTask
from src.launcher.tray import HINT_MARKER, LEGACY_TASK_MARKER, RunWatcher, TrayApp
from tests.test_launcher import _launcher, free_port, windows_only

# -- autostart ------------------------------------------------------------------------------


class _Registry:
    def __init__(self, value: str | None = None) -> None:
        self.value = value

    def autostart(self, root: Path) -> Autostart:
        def delete() -> None:
            self.value = None

        return Autostart(root, read=lambda: self.value, delete=delete)


def test_autostart_command_starts_the_tray_without_a_window(tmp_path: Path) -> None:
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime" / "pythonw.exe").write_bytes(b"")
    assert command(tmp_path) == f'"{tmp_path / "runtime" / "pythonw.exe"}" -m src.launcher tray --window none'


def test_autostart_never_removes_another_installations_value(tmp_path: Path) -> None:
    reg = _Registry('"C:\\Other\\runtime\\pythonw.exe" -m src.launcher tray --window none')
    auto = reg.autostart(tmp_path)
    assert not auto.enabled()
    auto.disable()
    assert reg.value is not None  # left alone


def test_autostart_cli(tmp_path: Path, monkeypatch, capsys) -> None:
    from src.launcher.__main__ import cmd_autostart

    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime" / "pythonw.exe").write_bytes(b"")
    reg = _Registry(command(tmp_path))
    auto = reg.autostart(tmp_path)
    monkeypatch.setattr(sys, "platform", "win32")
    assert cmd_autostart(auto, "off", run.Output(None)) == 0 and reg.value is None
    assert "Start with Windows: off" in capsys.readouterr().out


def test_autostart_refused_outside_the_installed_app(tmp_path: Path, monkeypatch, capsys) -> None:
    # Windows starts the Run value from a folder of its choosing: a source checkout's
    # venv cannot import src there, and pythonw would fail without a word.
    from src.launcher.__main__ import cmd_autostart

    reg = _Registry()
    auto = reg.autostart(tmp_path)  # no runtime\pythonw.exe: a source checkout
    monkeypatch.setattr(sys, "platform", "win32")
    assert not auto.supported
    assert cmd_autostart(auto, "off", run.Output(None)) == 2
    assert "installed Windows app" in capsys.readouterr().out and reg.value is None


# -- run notifications -------------------------------------------------------------------------


def _runs(*runs: dict) -> tuple[int, bytes]:
    return 200, json.dumps(list(runs)).encode()


class _Backend:
    """Answers the tray's polls by path; each value is a list of answers served in turn (the last
    one repeats), so a test scripts what the backend says poll after poll."""

    def __init__(self, **paths: list) -> None:
        self.paths = {"runs": [(200, b"[]")], "strong": [(200, b"[]")], "settings": [None],
                      "hellowork": [None]}
        self.paths.update(paths)
        self.urls: list[str] = []

    def __call__(self, url: str):  # noqa: ANN204
        self.urls.append(url)
        key = ("runs" if "/pipeline/runs" in url else "strong" if "min_tier=strong" in url else
               "settings" if "/settings/notifications" in url else "hellowork")
        answers = self.paths[key]
        return answers.pop(0) if len(answers) > 1 else answers[0]


def _settings(**categories: bool) -> tuple[int, bytes]:
    return 200, json.dumps({"categories": categories}).encode()


def _strong(n: int) -> tuple[int, bytes]:
    return 200, json.dumps([{"id": str(i)} for i in range(n)]).encode()


def test_run_watcher_announces_only_runs_finishing_after_start() -> None:
    backend = _Backend(runs=[
        _runs({"id": "old", "status": "completed"}),
        _runs({"id": "old", "status": "completed"}),
        _runs({"id": "new", "status": "running"}),
        _runs({"id": "new", "status": "completed"}),
        _runs({"id": "new", "status": "completed"}),
        _runs({"id": "next", "status": "failed"}),
        None,
        (200, b"not json"),
    ], strong=[_strong(5)])
    watcher = RunWatcher("http://127.0.0.1:1", fetch=backend)
    messages = [watcher.poll() for _ in range(8)]
    assert messages[:3] == [[], [], []]  # the run that existed before start is not news
    assert messages[3] == ["Job search finished: 5 strong match(es). Open the app to see them."]
    assert messages[4] == []  # announced once
    assert len(messages[5]) == 1 and "failed" in messages[5][0]
    assert messages[6:] == [[], []]


def test_run_watcher_first_run_ever_is_announced() -> None:
    backend = _Backend(runs=[(200, b"[]"), _runs({"id": "r1", "status": "completed"})], strong=[_strong(3)])
    watcher = RunWatcher("http://127.0.0.1:1", fetch=backend)
    assert watcher.poll() == []
    assert watcher.poll() == ["Job search finished: 3 strong match(es). Open the app to see them."]


def test_a_search_without_strong_matches_is_not_announced() -> None:
    backend = _Backend(runs=[(200, b"[]"), _runs({"id": "r1", "status": "completed"})], strong=[_strong(0)])
    watcher = RunWatcher("http://127.0.0.1:1", fetch=backend)
    assert watcher.poll() == [] and watcher.poll() == []


def test_only_the_categories_the_user_opted_into_are_announced() -> None:
    off = _settings(strong_matches=False, search_failed=False, source_paused=False)
    backend = _Backend(runs=[(200, b"[]"), _runs({"id": "r1", "status": "completed"}),
                             _runs({"id": "r2", "status": "failed"})],
                       strong=[_strong(4)], settings=[off])
    watcher = RunWatcher("http://127.0.0.1:1", fetch=backend)
    assert [watcher.poll() for _ in range(3)] == [[], [], []]
    assert not any("min_tier" in url for url in backend.urls)   # nothing is even counted when off


def _status(state: str, scan: dict | None = None) -> tuple[int, bytes]:
    return 200, json.dumps({"state": state, "last_scan": scan}).encode()


def test_source_pauses_rate_limits_and_failures_follow_their_categories() -> None:
    on = _settings(strong_matches=True, search_failed=True, source_paused=True)
    backend = _Backend(settings=[on], hellowork=[
        _status("running"),
        _status("paused"),                                                     # the user paused it
        _status("idle", {"id": "h2", "status": "failed", "error": "HTTP 429 Too Many Requests"}),
        _status("idle", {"id": "h3", "status": "failed", "error": "page format changed"}),
    ])
    watcher = RunWatcher("http://127.0.0.1:1", fetch=backend)
    assert watcher.poll() == []                                                # state recorded only
    assert watcher.poll() == ["HelloWork search paused. It continues after your next search, or when you resume the scans."]
    assert watcher.poll() == ["HelloWork stopped: rate-limited. A later search tries again once the wait is over."]
    assert watcher.poll() == ["The HelloWork search failed. Open the app to see why."]
    assert watcher.poll() == []


def test_source_paused_is_off_by_default() -> None:
    backend = _Backend(hellowork=[_status("running"), _status("paused")])     # settings unreachable
    watcher = RunWatcher("http://127.0.0.1:1", fetch=backend)
    assert watcher.poll() == [] and watcher.poll() == []


def test_a_notification_fires_on_a_fixture_run(tmp_path: Path) -> None:
    # plan F2.4 "Verify": a finished fixture run makes the tray icon show a Windows notification
    launcher = _FakeLauncher(tmp_path)
    launcher.backend_url = "http://127.0.0.1:1"
    backend = _Backend(runs=[(200, b"[]"), _runs({"id": "fixture", "status": "completed"})],
                       strong=[_strong(2)])
    app = TrayApp(launcher, _Registry().autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher(lambda: launcher.backend_url, fetch=backend))
    app.icon = _FakeIcon("", None, "", None)
    import src.launcher.tray as tray_module

    waits = iter([False, True])                         # one polling interval, then the app stops
    app._done.wait = lambda _timeout=None: next(waits)  # type: ignore[method-assign]
    tray_module.TrayApp._watch_runs(app)
    assert app.icon.notes == ["Job search finished: 2 strong match(es). Open the app to see them."]


# -- tray actions -------------------------------------------------------------------------------


class _FakeIcon:
    def __init__(self, name, image, title, menu) -> None:  # noqa: ANN001
        self.menu, self.notes, self.visible, self.stopped = menu, [], False, threading.Event()

    def notify(self, message: str, title: str) -> None:
        self.notes.append(message)

    def run(self, setup) -> None:  # noqa: ANN001
        setup(self)
        self.stopped.wait(30)

    def stop(self) -> None:
        self.stopped.set()


def _fake_pystray() -> SimpleNamespace:
    class MenuItem:
        def __init__(self, text, action, **kw) -> None:  # noqa: ANN001
            self.text, self.action, self.kw = text, action, kw

    class Menu:
        SEPARATOR = None

        def __init__(self, *items) -> None:  # noqa: ANN002
            self.items = [i for i in items if i is not None]

    return SimpleNamespace(Icon=_FakeIcon, Menu=Menu, MenuItem=MenuItem)


def _item(app: TrayApp, text: str):  # noqa: ANN202
    return next(i for i in app.icon.menu.items if i.text == text)


class _FakeLauncher:
    def __init__(self, tmp_path: Path) -> None:
        self.s = SimpleNamespace(root=tmp_path, logs_dir=tmp_path / "logs", backend_url="http://127.0.0.1:1")
        self.backend_url: str | None = None
        self.out = run.Output(None)
        self.graceful_stop_s = 1
        self.stop = threading.Event()
        self.notify = None
        self.windows = 0

    def open_window(self) -> None:
        self.windows += 1

    def request_stop(self) -> None:
        self.stop.set()

    def run(self, on_ready) -> int:  # noqa: ANN001
        on_ready()
        self.stop.wait(30)
        return 0


def test_tray_quit_stops_the_launcher_and_the_icon(tmp_path: Path) -> None:
    launcher = _FakeLauncher(tmp_path)
    reg = _Registry()
    app = TrayApp(launcher, reg.autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(),
                  watcher=RunWatcher("x", fetch=lambda _u: None))
    t = threading.Thread(target=lambda: setattr(app, "code", app.run()))
    t.start()
    deadline = time.monotonic() + 10
    while app.icon is None or not app.icon.notes:
        assert time.monotonic() < deadline, "the first-run hint was never shown"
        time.sleep(0.05)
    assert "keeps running" in app.icon.notes[0] and (launcher.s.logs_dir / HINT_MARKER).exists()

    assert all(i.text != "Start with Windows" for i in app.icon.menu.items)

    _item(app, "Quit").action()
    t.join(15)
    assert not t.is_alive() and launcher.stop.is_set() and app.code == 0  # type: ignore[attr-defined]


class _FailingLauncher(_FakeLauncher):
    def __init__(self, tmp_path: Path, error: Exception | None = None) -> None:
        super().__init__(tmp_path)
        self.error = error
        self.lines: list[str] = []
        self.out = self.lines.append  # type: ignore[assignment]

    def run(self, on_ready) -> int:  # noqa: ANN001
        if self.error is not None:
            raise self.error
        return 1  # e.g. the port is taken: never ready


def _run_failing(tmp_path: Path, launcher: _FakeLauncher) -> tuple[TrayApp, list[str]]:
    alerts: list[str] = []
    app = TrayApp(launcher, _Registry().autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher("x", fetch=lambda _u: None),
                  alert=alerts.append)
    t = threading.Thread(target=lambda: setattr(app, "code", app.run()))
    t.start()
    t.join(15)
    assert not t.is_alive()
    return app, alerts


def test_a_failed_start_is_reported_not_silent(tmp_path: Path) -> None:
    app, alerts = _run_failing(tmp_path, _FailingLauncher(tmp_path))
    assert app.code == 1 and len(alerts) == 1 and "could not start" in alerts[0]  # type: ignore[attr-defined]


def test_an_unexpected_error_is_logged_and_reported(tmp_path: Path) -> None:
    launcher = _FailingLauncher(tmp_path, RuntimeError("boom"))
    app, alerts = _run_failing(tmp_path, launcher)
    assert app.code == 1 and len(alerts) == 1  # type: ignore[attr-defined]
    assert any("RuntimeError: boom" in line for line in launcher.lines)


def test_quit_after_ready_shows_no_alert(tmp_path: Path) -> None:
    alerts: list[str] = []
    launcher = _FakeLauncher(tmp_path)
    app = TrayApp(launcher, _Registry().autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher("x", fetch=lambda _u: None),
                  alert=alerts.append)
    t = threading.Thread(target=app.run)
    t.start()
    deadline = time.monotonic() + 10
    while not app._ready.is_set():
        assert time.monotonic() < deadline
        time.sleep(0.05)
    launcher.request_stop()
    t.join(15)
    assert not t.is_alive() and alerts == []


def test_first_run_hint_is_shown_once(tmp_path: Path) -> None:
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / HINT_MARKER).touch()
    app = TrayApp(_FakeLauncher(tmp_path), _Registry().autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher("x", fetch=lambda _u: None))
    app.icon = _FakeIcon("", None, "", None)
    app._on_ready()
    app._done.set()
    assert app.icon.notes == []


def test_open_waits_for_a_backend_that_answered_with_our_token(tmp_path: Path) -> None:
    launcher = _FakeLauncher(tmp_path)                        # backend_url None: not verified yet
    app = TrayApp(launcher, _Registry().autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher(lambda: None, fetch=lambda _u: None))
    app.icon = _FakeIcon("", None, "", None)
    app.open_dashboard()
    assert launcher.windows == 0 and "still starting" in app.icon.notes[0]
    assert app.watcher.poll() == []                           # nothing is fetched from an unknown port
    launcher.backend_url = "http://127.0.0.1:51234"
    app.open_dashboard()                                      # opens, or focuses, the app window
    assert launcher.windows == 1


def test_tray_pauses_and_resumes_the_scans(tmp_path: Path, monkeypatch) -> None:
    launcher = _FakeLauncher(tmp_path)
    launcher.backend_url = "http://127.0.0.1:51234"
    posted: list[str] = []
    monkeypatch.setattr("src.launcher.core.http_post", lambda url, timeout_s=10.0: posted.append(url) or (200, b"{}"))
    app = TrayApp(launcher, _Registry().autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher(lambda: None, fetch=lambda _u: None))
    app.icon = _FakeIcon("", None, "", app.menu())
    pause, resume = _item(app, "Pause scans"), _item(app, "Resume scans")
    assert pause.kw["visible"](pause) and not resume.kw["visible"](resume)
    pause.action()
    assert posted == ["http://127.0.0.1:51234/api/scheduler/pause"] and app.scans_paused
    assert not pause.kw["visible"](pause) and resume.kw["visible"](resume)
    resume.action()
    assert posted[-1].endswith("/api/scheduler/resume") and not app.scans_paused
    monkeypatch.setattr("src.launcher.core.http_post", lambda url, timeout_s=10.0: (503, b""))
    pause.action()
    assert not app.scans_paused and "Could not pause" in app.icon.notes[-1]


# -- backend restart (real processes, as in test_launcher) ----------------------------------------------


@windows_only  # job objects, like the other real-process launcher tests
def test_tray_launcher_restarts_a_crashed_backend_once(tmp_path, monkeypatch):
    port = free_port()
    launcher = _launcher(tmp_path, port, monkeypatch)
    launcher.backend_restarts = 1
    launcher.handle_signals = False
    notes: list[str] = []
    launcher.notify = notes.append
    result: dict[str, int] = {}
    t = threading.Thread(target=lambda: result.setdefault("code", launcher.run()))
    t.start()
    try:
        deadline = time.monotonic() + 60
        # launcher.port, not only an answer: until the launcher itself has seen the backend ready,
        # a kill is a failed start ("exited during startup"), which it rightly does not restart
        while launcher.port is None or core.probe_backend(port, 0.5) is not Backend.OURS:
            assert t.is_alive(), "the launcher stopped before the backend was ready"
            assert time.monotonic() < deadline, "backend never started"
            time.sleep(0.2)
        first = launcher.children["backend"]
        first.kill()  # a crash
        deadline = time.monotonic() + 60
        while True:
            current = launcher.children.get("backend")
            if current is not None and current is not first and \
                    core.probe_backend(port, 0.5) is Backend.OURS:
                break
            assert t.is_alive(), "the launcher stopped instead of restarting the backend"
            assert time.monotonic() < deadline, "backend was not restarted"
            time.sleep(0.2)
        while not notes:  # the notification follows the readiness check
            assert time.monotonic() < deadline, "no notification after the restart"
            time.sleep(0.1)
        assert "restarted" in notes[0]
    finally:
        launcher.request_stop()
        t.join(60)
    assert result.get("code") == 0


@pytest.mark.skipif(sys.platform != "win32", reason="the real pystray backend needs Windows")
def test_pystray_and_pillow_import_on_windows() -> None:
    import pystray  # noqa: F401
    from PIL import Image

    icon = Path(__file__).resolve().parents[1] / "packaging" / "windows" / "FindYourJob.ico"
    assert Image.open(icon).size[0] > 0


# -- graceful stop without a console ------------------------------------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="named events are Windows-only")
def test_backend_stops_gracefully_when_the_launcher_sets_its_event(monkeypatch) -> None:
    import signal

    from src.api import stop_signal
    from src.launcher.winproc import STOP_EVENT_ENV, StopEvent

    name = f"FindYourJobWithAI.test-stop.{time.monotonic_ns()}"
    monkeypatch.setenv(STOP_EVENT_ENV, name)
    raised = threading.Event()
    monkeypatch.setattr(stop_signal.signal, "raise_signal",
                        lambda sig: raised.set() if sig == signal.SIGBREAK else None)
    event = stop_signal.start_stop_signal_watcher()
    assert event is not None
    try:
        assert StopEvent(name).signal_existing()
        assert raised.wait(10), "SIGBREAK was not raised"
    finally:
        event.close()


def test_no_stop_event_without_the_launcher(monkeypatch) -> None:
    from src.api import stop_signal
    from src.launcher.winproc import STOP_EVENT_ENV

    monkeypatch.delenv(STOP_EVENT_ENV, raising=False)
    assert stop_signal.start_stop_signal_watcher() is None


def test_a_scan_stopped_on_a_rate_limit_is_announced_once() -> None:
    on = _settings(strong_matches=True, search_failed=True, source_paused=True)
    backend = _Backend(settings=[on], hellowork=[_status("running"), _status("rate_limited"),
                                                 _status("rate_limited")])
    watcher = RunWatcher("http://127.0.0.1:1", fetch=backend)
    assert watcher.poll() == []
    assert watcher.poll() == ["HelloWork paused: rate-limited. It continues after a later search, once the wait is over."]
    assert watcher.poll() == []


# -- start-up entries removed at launch (issue #344, owner Q9 and Q14) ----------------------------


class _Lines(_FakeLauncher):
    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        self.lines: list[str] = []
        self.out = self.lines.append  # type: ignore[assignment]


def _launch(tmp_path: Path, autostart: Autostart, legacy_task: LegacyStartupTask | None = None,
            launcher: _FakeLauncher | None = None) -> tuple[TrayApp, _FakeLauncher]:
    """Run the tray until it is ready, then quit it; returns the app and its launcher."""
    launcher = launcher or _Lines(tmp_path)
    app = TrayApp(launcher, autostart, pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher("x", fetch=lambda _u: None),
                  legacy_task=legacy_task)
    t = threading.Thread(target=lambda: setattr(app, "code", app.run()))
    t.start()
    deadline = time.monotonic() + 10
    while not app._ready.is_set():
        assert time.monotonic() < deadline, "the tray never started"
        time.sleep(0.02)
    if app.legacy_thread is not None:
        app.legacy_thread.join(10)
    launcher.request_stop()
    t.join(15)
    assert not t.is_alive() and app.code == 0  # type: ignore[attr-defined]
    return app, launcher


class _Schtasks:
    """Records schtasks argument lists; answers with the scripted return codes in turn."""

    def __init__(self, *codes: int, error: Exception | None = None, output: str = "") -> None:
        self.codes, self.error, self.output = list(codes), error, output
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if self.error is not None:
            raise self.error
        return subprocess.CompletedProcess(args, self.codes.pop(0), self.output, "")


_QUERY = ["schtasks", "/Query", "/TN", "FindYourJobWithAI_Backend"]
_DELETE = ["schtasks", "/Delete", "/TN", "FindYourJobWithAI_Backend", "/F"]


def test_tray_start_removes_this_installations_start_up_entry(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(Autostart, "supported", property(lambda _self: True))
    reg = _Registry(command(tmp_path))
    _app, launcher = _launch(tmp_path, reg.autostart(tmp_path))
    assert reg.value is None
    assert any("Start with Windows removed" in line for line in launcher.lines)  # type: ignore[attr-defined]


def test_tray_start_survives_a_failing_or_unsupported_autostart(tmp_path: Path, monkeypatch) -> None:
    deletes: list[int] = []
    unsupported = Autostart(tmp_path, read=lambda: command(tmp_path), delete=lambda: deletes.append(1))
    _launch(tmp_path, unsupported)                             # Linux / no runtime: supported is False
    assert deletes == []

    def no_winreg() -> None:
        raise ModuleNotFoundError("No module named 'winreg'")

    monkeypatch.setattr(Autostart, "supported", property(lambda _self: True))
    failing = Autostart(tmp_path, read=lambda: command(tmp_path), delete=no_winreg)
    _app, launcher = _launch(tmp_path, failing)
    assert any("winreg" in line for line in launcher.lines)  # type: ignore[attr-defined]


def test_first_launch_removes_the_1x_startup_task(tmp_path: Path) -> None:
    assert TASK_NAME == "FindYourJobWithAI_Backend"
    schtasks = _Schtasks(0, 0)
    _app, launcher = _launch(tmp_path, _Registry().autostart(tmp_path),
                             LegacyStartupTask(run=schtasks, platform="win32"))
    assert schtasks.calls == [_QUERY, _DELETE]
    assert "Removed the old 1.x start-up task FindYourJobWithAI_Backend." in launcher.lines  # type: ignore[attr-defined]
    assert (tmp_path / "logs" / LEGACY_TASK_MARKER).exists()


def test_an_absent_1x_task_is_not_an_error(tmp_path: Path) -> None:
    schtasks = _Schtasks(1, output="ERROR: The system cannot find the file specified.")
    task = LegacyStartupTask(run=schtasks, platform="win32")
    _app, launcher = _launch(tmp_path, _Registry().autostart(tmp_path), task)
    assert schtasks.calls == [_QUERY]
    found = [line for line in launcher.lines if "not found" in line]  # type: ignore[attr-defined]
    assert found == ["Old 1.x start-up task not found (schtasks /Query: "
                     "ERROR: The system cannot find the file specified.)."]
    assert (tmp_path / "logs" / LEGACY_TASK_MARKER).exists()

    _launch(tmp_path, _Registry().autostart(tmp_path), task)   # the next launch: checked once only
    assert schtasks.calls == [_QUERY]


@pytest.mark.parametrize("make", [
    lambda: _Schtasks(0, 1, output="ERROR: Access is denied."),
    lambda: _Schtasks(error=FileNotFoundError("schtasks")),
    lambda: _Schtasks(error=subprocess.TimeoutExpired(["schtasks"], 15)),
], ids=["delete-fails", "no-schtasks", "timeout"])
def test_a_failing_schtasks_is_logged_and_the_tray_still_starts(tmp_path: Path, make) -> None:  # noqa: ANN001
    schtasks = make()
    _app, launcher = _launch(tmp_path, _Registry().autostart(tmp_path),
                             LegacyStartupTask(run=schtasks, platform="win32"))
    failed = [line for line in launcher.lines if line.startswith("Could not remove")]  # type: ignore[attr-defined]
    assert len(failed) == 1
    assert failed[0].endswith("Remove it with schtasks /Delete /TN FindYourJobWithAI_Backend /F.")
    assert not (tmp_path / "logs" / LEGACY_TASK_MARKER).exists()   # the next launch tries again


def test_a_slow_schtasks_does_not_delay_the_tray(tmp_path: Path) -> None:
    release = threading.Event()

    def slow(args: list[str]) -> subprocess.CompletedProcess[str]:
        release.wait(10)
        return subprocess.CompletedProcess(args, 1, "", "")

    launcher = _Lines(tmp_path)
    app = TrayApp(launcher, _Registry().autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher("x", fetch=lambda _u: None),
                  legacy_task=LegacyStartupTask(run=slow, platform="win32"))
    t = threading.Thread(target=app.run)
    t.start()
    try:
        deadline = time.monotonic() + 10
        while not app._ready.is_set():                         # the launcher's run was called
            assert time.monotonic() < deadline, "the tray waited for schtasks"
            time.sleep(0.02)
        assert app.icon.visible and not release.is_set()
    finally:
        release.set()
        launcher.request_stop()
        t.join(15)
    assert not t.is_alive()


def test_nothing_is_called_off_windows(tmp_path: Path) -> None:
    schtasks = _Schtasks()
    _launch(tmp_path, _Registry().autostart(tmp_path), LegacyStartupTask(run=schtasks, platform="linux"))
    assert schtasks.calls == []


def test_the_tray_removes_no_task_unless_given_one(tmp_path: Path, monkeypatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr("src.launcher.legacy_task._run", lambda args: calls.append(args))
    app, _launcher = _launch(tmp_path, _Registry().autostart(tmp_path))
    assert app.legacy_task is None and calls == []
    assert not (tmp_path / "logs" / LEGACY_TASK_MARKER).exists()


def test_schtasks_output_that_is_not_valid_text_never_raises() -> None:
    """schtasks writes the OEM code page: undecodable bytes are replaced, never a UnicodeDecodeError
    (which would leave no marker and retry at every launch)."""
    from src.launcher.legacy_task import _run

    result = _run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'\\x81\\x8d\\xff ok')"])
    assert result.returncode == 0 and result.stdout.endswith(" ok")


def test_schtasks_output_is_read_in_the_oem_code_page_on_windows(monkeypatch) -> None:
    from src.launcher import legacy_task

    seen: dict = {}

    def fake_run(args, **kwargs):  # noqa: ANN001, ANN003
        seen.update(kwargs)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(legacy_task.subprocess, "run", fake_run)
    monkeypatch.setattr(legacy_task.sys, "platform", "win32")
    legacy_task._run(["schtasks", "/Query", "/TN", TASK_NAME])
    assert seen["encoding"] == "oem" and seen["errors"] == "replace" and seen["timeout"] == 15


# -- the day's scan at sign-in (issue #365) ----------------------------------------------------


def _collecting(tmp_path: Path, monkeypatch, answers: list, stop_after: int) -> tuple[list[str], list[float]]:
    launcher = _FakeLauncher(tmp_path)
    launcher.backend_url = "http://127.0.0.1:51234"
    posted: list[str] = []
    waits: list[float] = []
    monkeypatch.setattr("src.launcher.core.http_post", lambda url: posted.append(url) or answers.pop(0))
    app = TrayApp(launcher, _Registry().autostart(tmp_path), pystray=_fake_pystray(),  # type: ignore[arg-type]
                  image_loader=lambda _p: object(), watcher=RunWatcher("x", fetch=lambda _u: None),
                  collect=True)
    app._done.wait = lambda s=None: waits.append(s) or len(waits) >= stop_after  # type: ignore[method-assign]
    app._collect_daily()
    return posted, waits


def test_collect_asks_for_the_days_scan_and_retries_soon_when_refused(tmp_path: Path, monkeypatch) -> None:
    posted, waits = _collecting(tmp_path, monkeypatch, [None, (409, b""), (200, b"{}")], stop_after=3)
    assert posted == ["http://127.0.0.1:51234/api/scheduler/collect"] * 3
    assert waits == [60.0, 60.0, 1800.0]


def test_only_collect_mode_asks_for_the_days_scan(tmp_path: Path, monkeypatch) -> None:
    asked = threading.Event()
    monkeypatch.setattr(TrayApp, "_collect_daily", lambda _self: asked.set())
    for collect in (False, True):
        app = TrayApp(_FakeLauncher(tmp_path), _Registry().autostart(tmp_path),  # type: ignore[arg-type]
                      pystray=_fake_pystray(), image_loader=lambda _p: object(),
                      watcher=RunWatcher("x", fetch=lambda _u: None), collect=collect)
        app._done.set()
        app._on_ready()
        assert asked.wait(5 if collect else 0.2) is collect


def test_collect_is_an_option_of_the_tray_command_only() -> None:
    from src.launcher.__main__ import parse

    assert parse(["tray", "--window", "none", "--collect"]).collect is True
    assert parse(["tray"]).collect is False
    with pytest.raises(SystemExit):
        parse(["start", "--collect"])
