"""The Windows launcher (src/launcher): probes, ownership, start/stop lifecycle.

The real backend is never started here: the lifecycle tests swap in a tiny HTTP
server that answers /api/health like the backend does, run from a temporary root.
"""

from __future__ import annotations

import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from src.launcher import core, run
from src.launcher.core import Backend, Level, Settings
from src.launcher.winproc import IS_WINDOWS, JobObject, StopEvent, process_alive, process_creation_time

windows_only = pytest.mark.skipif(not IS_WINDOWS, reason="Windows job objects / named events")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _Server:
    """In-process HTTP server answering fixed (status, body) per path."""

    def __init__(self, routes: dict[str, tuple[int, bytes]]) -> None:
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                status, body = routes.get(self.path, (404, b'{"detail": "Not Found"}'))
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: object) -> None:
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture()
def server():
    servers: list[_Server] = []

    def make(routes: dict[str, tuple[int, bytes]]) -> _Server:
        s = _Server(routes)
        servers.append(s)
        return s

    yield make
    for s in servers:
        s.close()


# -- configuration -------------------------------------------------------------------------


def test_settings_precedence(tmp_path):
    (tmp_path / ".env").write_text("FYJ_PORT=8100\n", encoding="utf-8")
    s = Settings.load(tmp_path, environ={})
    assert s.backend_port == 8100
    assert Settings.load(tmp_path, environ={"FYJ_PORT": "8200"}).backend_port == 8200
    assert Settings.load(tmp_path, environ={}, backend_port=9000).backend_port == 9000


def test_settings_bad_port_falls_back(tmp_path):
    for bad in ("eighty", "70000"):
        s = Settings.load(tmp_path, environ={"FYJ_PORT": bad})
        assert s.backend_port == 0 and not s.fixed_port      # a free port is chosen at start


def test_port_is_dynamic_unless_fixed(tmp_path):
    assert not Settings.load(tmp_path, environ={}).fixed_port
    assert Settings.load(tmp_path, environ={"FYJ_PORT": "8100"}).fixed_port


def test_dev_mode_keeps_the_fixed_dev_port(tmp_path, monkeypatch):
    from src.launcher import __main__ as cli

    seen: dict[str, Settings] = {}

    class FakeLauncher:
        def __init__(self, settings, *a, **k):
            seen["s"] = settings

        def run(self):
            return 0

    monkeypatch.setattr(cli, "Launcher", FakeLauncher)
    monkeypatch.setattr(core, "project_root", lambda: tmp_path)
    monkeypatch.setattr(cli.os, "chdir", lambda _p: None)
    monkeypatch.delenv("FYJ_PORT", raising=False)
    assert cli.main(["dev"]) == 0 and seen["s"].backend_port == core.DEFAULT_BACKEND_PORT
    assert cli.main(["start"]) == 0 and seen["s"].backend_port == 0


def test_stop_event_name_is_per_checkout(tmp_path):
    a = Settings(root=tmp_path / "a").stop_event_name
    b = Settings(root=tmp_path / "b").stop_event_name
    assert a != b and "\\" not in a


# -- probes --------------------------------------------------------------------------------


def test_probe_backend_free():
    assert core.probe_backend(free_port(), timeout_s=0.5) is Backend.FREE


def test_probe_backend_ours(server):
    s = server({"/api/health": (200, json.dumps({"status": "ok", "app": core.APP_ID}).encode())})
    assert core.probe_backend(s.port) is Backend.OURS


def test_probe_backend_recognises_backend_without_health(server):
    # an older backend answers unknown paths with the SPA page; its OpenAPI title names it
    s = server({"/api/health": (200, b"<!doctype html><html></html>"),
                "/api/openapi.json": (200, json.dumps({"info": {"title": core.APP_TITLE}}).encode())})
    assert core.probe_backend(s.port) is Backend.OURS


def test_probe_backend_reads_a_large_openapi_document(server):
    # the real document is far larger than one probe read (regression: it was truncated)
    doc = {"info": {"title": core.APP_TITLE}, "paths": {f"/api/p{i}": {} for i in range(20000)}}
    body = json.dumps(doc).encode()
    assert len(body) > 200_000
    s = server({"/api/health": (200, b"<!doctype html>"), "/api/openapi.json": (200, body)})
    assert core.probe_backend(s.port) is Backend.OURS


def test_probe_backend_foreign(server):
    s = server({"/api/health": (200, b'{"status": "ok"}')})
    assert core.probe_backend(s.port) is Backend.FOREIGN


def test_probe_backend_with_a_token_accepts_only_that_instance(server):
    mine = server({"/api/health": (200, json.dumps({"app": core.APP_ID, "instance_token": "tok"}).encode())})
    other = server({"/api/health": (200, json.dumps({"app": core.APP_ID, "instance_token": "x"}).encode())})
    silent = server({"/api/health": (200, json.dumps({"app": core.APP_ID}).encode())})  # no token for us
    assert core.probe_backend(mine.port, token="tok") is Backend.OURS
    assert core.probe_backend(other.port, token="tok") is Backend.OTHER
    assert core.probe_backend(silent.port, token="tok") is Backend.OTHER
    assert core.probe_backend(free_port(), timeout_s=0.5, token="tok") is Backend.FREE


def _owner_only(path: Path) -> bool:
    """This account and SYSTEM only, protected: nothing inherited from data/ (other accounts may read it)."""
    from src.launcher.winproc import current_user_sid

    script = ("$a = Get-Acl -LiteralPath $env:FYJ_FILE; 'protected=' + $a.AreAccessRulesProtected; "
              "$a.Access | ForEach-Object { $_.IdentityReference.Translate("
              "[Security.Principal.SecurityIdentifier]).Value + ' inherited=' + $_.IsInherited }")
    acl = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                         env={**os.environ, "FYJ_FILE": str(path)},
                         capture_output=True, text=True, timeout=60).stdout.split()
    return sorted(acl) == sorted(["protected=True", str(current_user_sid()), "inherited=False",
                                  "S-1-5-18", "inherited=False"])


@windows_only
def test_the_lock_file_is_owner_only_from_its_creation(tmp_path):
    # review finding: the file used to be created with the folder's inherited ACL and restricted
    # afterwards, a window in which another account could open a handle and read the token later
    from src.launcher.winproc import _create_private

    (tmp_path / "state").mkdir()
    tmp = tmp_path / "state" / "instance.json.tmp"
    fd = _create_private(tmp)
    try:
        assert tmp.stat().st_size == 0 and _owner_only(tmp)     # restricted before any byte is written
        with pytest.raises(FileExistsError):
            _create_private(tmp)                                 # never reuses a file planted there
    finally:
        os.close(fd)


def test_instance_lock_roundtrip_is_private(tmp_path):
    settings = Settings(root=tmp_path)
    inst = core.Instance(pid=1, created=2, port=51234, instance_token="secret-token",
                         install_path=str(tmp_path), version="1.0.0")
    leftover = settings.state_dir / "api-port.json"        # written by older versions only
    leftover.parent.mkdir(parents=True, exist_ok=True)
    leftover.write_text('{"pid": 1, "port": 51234}', encoding="utf-8")
    inst.save(settings)
    assert core.Instance.load(settings.instance_file) == inst
    if IS_WINDOWS:
        assert _owner_only(settings.instance_file)
    else:
        assert settings.instance_file.stat().st_mode & 0o077 == 0
    core.Instance.remove(settings)
    assert not settings.instance_file.exists() and not leftover.exists()


# -- prerequisites and commands ------------------------------------------------------------


def _frontend(root: Path, *, built: bool, deps: bool) -> Path:
    fe = root / "frontend"
    (fe / "src").mkdir(parents=True)
    (fe / "src" / "main.tsx").write_text("x", encoding="utf-8")
    if deps:
        vite = fe / "node_modules" / "vite" / "bin" / "vite.js"
        vite.parent.mkdir(parents=True)
        vite.write_text("", encoding="utf-8")
    if built:
        (fe / "dist").mkdir()
        (fe / "dist" / "index.html").write_text("<html></html>", encoding="utf-8")
    return fe


def test_frontend_stale_when_sources_newer(tmp_path):
    fe = _frontend(tmp_path, built=True, deps=True)
    old = time.time() - 100
    os.utime(fe / "dist" / "index.html", (old, old))
    assert core.frontend_state(tmp_path).stale
    os.utime(fe / "src" / "main.tsx", (old - 100, old - 100))
    assert not core.frontend_state(tmp_path).stale


def test_unbuilt_dashboard_without_node_is_an_error(tmp_path, monkeypatch):
    _frontend(tmp_path, built=False, deps=False)
    monkeypatch.setattr(core.shutil, "which", lambda _name: None)
    checks = {c.name: c for c in core.prerequisite_checks(tmp_path)}
    assert checks["dashboard"].level is Level.ERROR
    assert "Node.js" in checks["dashboard"].fix


def test_unbuilt_dashboard_with_node_is_built(tmp_path, monkeypatch):
    _frontend(tmp_path, built=False, deps=True)
    monkeypatch.setattr(core.shutil, "which", lambda _name: "node")
    checks = {c.name: c for c in core.prerequisite_checks(tmp_path)}
    assert checks["dashboard"].level is Level.INFO


def test_backend_binds_loopback_only():
    cmd = core.backend_command("C:\\Program Files\\Python\\python.exe", 8123)
    assert cmd[cmd.index("--host") + 1] == "127.0.0.1"
    assert cmd[0] == "C:\\Program Files\\Python\\python.exe"  # one argv item: spaces are safe
    assert "--reload" not in cmd


def test_backend_stops_within_the_launchers_grace_period():
    # an open dashboard keeps its live-events stream open: uvicorn waited for it until the launcher
    # killed the backend after GRACEFUL_STOP_S (seen in the 1.0.0 walkthrough)
    cmd = core.backend_command("python", 8123)
    assert float(cmd[cmd.index("--timeout-graceful-shutdown") + 1]) < run.GRACEFUL_STOP_S


def test_state_roundtrip_and_corrupt_file(tmp_path):
    path = tmp_path / "state.json"
    st = core.State(launcher_pid=1, launcher_created=2, mode="start",
                    components={"backend": core.Owned(3, 4, 8000)})
    st.save(path)
    loaded = core.State.load(path)
    assert loaded is not None and loaded.components["backend"].port == 8000
    path.write_text("{not json", encoding="utf-8")
    assert core.State.load(path) is None


def test_rotate_log_keeps_one_generation(tmp_path):
    log = tmp_path / "backend.log"
    log.write_bytes(b"x" * 20)
    core.rotate_log(log, max_bytes=10)
    assert not log.exists() and (tmp_path / "backend.log.1").read_bytes() == b"x" * 20


def test_cli_defaults_to_start():
    from src.launcher.__main__ import parse

    args = parse(["--port", "8100"])
    assert (args.command, args.port) == ("start", 8100)
    assert parse(["status"]).command == "status"


# -- process ownership ---------------------------------------------------------------------


def test_process_alive_checks_creation_time():
    me = os.getpid()
    created = process_creation_time(me)
    assert process_alive(me, created)
    if created is not None:
        assert not process_alive(me, created + 1)  # same pid, different process


@windows_only
def test_job_kills_child_and_grandchild_on_close(tmp_path):
    marker = tmp_path / "grandchild.pid"
    script = (
        "import os, subprocess, sys, time, pathlib\n"
        "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"pathlib.Path(r'{marker}.tmp').write_text(str(g.pid))\n"
        f"os.replace(r'{marker}.tmp', r'{marker}')\n"  # the marker never exists without the pid
        "time.sleep(60)\n"
    )
    job = JobObject()
    child = job.spawn([sys.executable, "-c", script], cwd=tmp_path, env=dict(os.environ),
                      log_path=tmp_path / "child.log")
    deadline = time.monotonic() + 30
    while not marker.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    grandchild = int(marker.read_text())
    assert process_alive(grandchild, None)
    job.close()  # what happens when the launcher dies, however it dies
    child.wait(timeout=10)
    deadline = time.monotonic() + 10
    while process_alive(grandchild, None) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not process_alive(grandchild, None)


@windows_only
def test_job_lists_children_and_grandchildren(tmp_path):
    job = JobObject()
    try:
        child = job.spawn([sys.executable, "-c", "import time; time.sleep(30)"], cwd=tmp_path,
                          env=dict(os.environ), log_path=tmp_path / "c.log")
        assert child.pid in job.pids()  # a venv's python.exe adds the real interpreter too
    finally:
        job.close()


@windows_only
def test_stop_event_single_instance_and_signal(tmp_path):
    name = Settings(root=tmp_path).stop_event_name
    owner = StopEvent(name)
    assert owner.create()
    try:
        assert not StopEvent(name).create()  # a second launcher is refused
        assert not owner.wait(0.05)
        assert StopEvent(name).signal_existing()
        assert owner.wait(1.0)
    finally:
        owner.close()
    assert not StopEvent(name).signal_existing()  # nothing left to signal


@windows_only
def test_a_stopping_owner_is_told_apart_from_a_running_one(tmp_path):
    name = Settings(root=tmp_path).stop_event_name
    assert not StopEvent(name).owner_stopping()               # nobody owns it
    owner = StopEvent(name)
    assert owner.create()
    try:
        assert not StopEvent(name).owner_stopping()           # running
        StopEvent(name).signal_existing()
        assert StopEvent(name).owner_stopping()               # stop requested, not finished
    finally:
        owner.close()


@windows_only
def test_a_start_while_the_app_is_stopping_waits_then_starts(tmp_path, monkeypatch):
    # seen in the 1.0.0 walkthrough: Stop, then Start a few seconds later -> "already running,
    # opening the dashboard", then the stopping launcher killed the backend: nothing was left running
    port = free_port()
    old = StopEvent(Settings(root=tmp_path).stop_event_name)
    assert old.create()
    old.signal_existing()                                      # the old launcher is stopping...
    threading.Timer(1.5, old.close).start()                    # ...and finishes 1.5 s later
    launcher = _launcher(tmp_path, port, monkeypatch)
    started: list[bool] = []
    monkeypatch.setattr(run.Launcher, "_start_all", lambda self: started.append(True) or 1)
    monkeypatch.setattr(run, "open_dashboard", lambda *a, **k: pytest.fail("opened a dying dashboard"))
    assert launcher.run() == 1                                 # _start_all's code: it did start
    assert started == [True]


# -- lifecycle -----------------------------------------------------------------------------

FAKE_BACKEND = """\
import http.server, json, os, sys
TOKEN = os.environ.pop("FYJ_INSTANCE_TOKEN", "")
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.path == "/api/health"
        health = {"status": "ok", "app": "find-your-job-with-ai", "pid": os.getpid(),
                  "version": "9.9.9", "instance_token": TOKEN}
        body = json.dumps(health if ok else {}).encode()
        self.send_response(200 if ok else 404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a):
        pass
class S(http.server.HTTPServer):
    allow_reuse_address = False  # on Windows it would share a port another program holds
S(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""


def _launcher(tmp_path: Path, port: int, monkeypatch, *, patch: bool = True) -> run.Launcher:
    if patch:
        script = tmp_path / "fake_backend.py"
        script.write_text(FAKE_BACKEND, encoding="utf-8")
        monkeypatch.setattr(core, "backend_command",
                            lambda python, p, reload=False: [python, str(script), str(p)])
        monkeypatch.setattr(core, "prerequisite_checks", lambda root: [])
        monkeypatch.setattr(run.Launcher, "_ensure_frontend", lambda self: True)
    settings = Settings(root=tmp_path, backend_port=port, startup_timeout_s=60)
    launcher = run.Launcher(settings, run.Output(None), mode="start", window="none")
    launcher.graceful_stop_s = 5
    return launcher


def test_launcher_starts_owns_and_stops_backend(tmp_path, monkeypatch):
    port = free_port()
    launcher = _launcher(tmp_path, port, monkeypatch)
    seen: dict[str, object] = {}

    def stop_when_ready() -> None:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if launcher.port is not None and "backend" in launcher.children:
                seen["pid"] = launcher.children["backend"].pid
                seen["state"] = core.State.load(launcher.s.state_file)
                seen["instance"] = core.Instance.load(launcher.s.instance_file)
                break
            time.sleep(0.2)
        launcher.stop_requested = True

    threading.Thread(target=stop_when_ready, daemon=True).start()
    assert launcher.run() == 0
    state = seen["state"]
    assert isinstance(state, core.State) and state.components["backend"].pid == seen["pid"]
    instance = seen["instance"]
    assert isinstance(instance, core.Instance)
    assert (instance.pid, instance.port, instance.version) == (os.getpid(), port, "9.9.9")
    assert instance.instance_token == launcher.token and instance.install_path == str(tmp_path)
    assert not process_alive(int(seen["pid"]), None)          # stopped with the launcher
    assert core.probe_backend(port, timeout_s=0.5) is Backend.FREE
    assert not launcher.s.state_file.exists()
    assert not launcher.s.instance_file.exists()
    assert not (launcher.s.state_dir / "api-port.json").exists()


def _until_ready(launcher: run.Launcher, then=None) -> threading.Thread:
    """Run ``then()`` once the launcher's backend answered with its token, then stop it."""

    def wait() -> None:
        deadline = time.monotonic() + 60
        while launcher.port is None and time.monotonic() < deadline:
            time.sleep(0.1)
        try:
            if then is not None:
                then()
        finally:
            launcher.stop_requested = True

    t = threading.Thread(target=wait, daemon=True)
    t.start()
    return t


def test_launcher_picks_a_free_port_when_none_is_fixed(tmp_path, monkeypatch):
    launcher = _launcher(tmp_path, 0, monkeypatch)
    seen: dict[str, object] = {}

    def look() -> None:
        seen["url"] = launcher.backend_url
        seen["instance"] = core.Instance.load(launcher.s.instance_file)

    _until_ready(launcher, look)
    assert launcher.run() == 0
    port = seen["instance"].port  # type: ignore[union-attr]
    assert seen["url"] == f"http://127.0.0.1:{port}" and port != core.DEFAULT_BACKEND_PORT


def test_a_dynamic_port_taken_meanwhile_is_replaced(tmp_path, monkeypatch, server):
    # the port is picked free, then bound by the backend a moment later: another program may take it first
    squatter = server({"/api/health": (200, b'{"hello": "world"}')})
    launcher = _launcher(tmp_path, 0, monkeypatch)
    picks = iter([squatter.port])
    real_free_port = core.free_port
    monkeypatch.setattr(core, "free_port", lambda: next(picks, None) or real_free_port())
    lines: list[str] = []
    launcher.out = lines.append  # type: ignore[assignment]
    _until_ready(launcher)
    assert launcher.run() == 0
    assert any(f"port {squatter.port} was taken" in line for line in lines)
    assert not any("exited during startup" in line for line in lines)
    assert launcher.children == {} and squatter.port != launcher.state.components["backend"].port


def test_a_stale_lock_is_recovered(tmp_path, monkeypatch):
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    settings = Settings(root=tmp_path)
    core.Instance(pid=dead.pid, created=1, port=free_port(), instance_token="old",
                  install_path=str(tmp_path), version="0.9").save(settings)
    launcher = _launcher(tmp_path, 0, monkeypatch)
    lines: list[str] = []
    launcher.out = lines.append  # type: ignore[assignment]
    seen: dict[str, object] = {}
    _until_ready(launcher, lambda: seen.update(instance=core.Instance.load(settings.instance_file)))
    assert launcher.run() == 0
    assert any(f"stale instance lock (pid {dead.pid})" in line for line in lines)
    instance = seen["instance"]
    assert isinstance(instance, core.Instance) and instance.pid == os.getpid()
    assert instance.instance_token == launcher.token != "old"


def test_status_reports_a_stale_lock(tmp_path):
    settings = Settings(root=tmp_path)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    core.Instance(pid=dead.pid, created=1, port=free_port(), instance_token="old",
                  install_path=str(tmp_path), version="").save(settings)
    rows = {name: text for _level, name, text in run.status_lines(settings)}
    assert "stale lock" in rows["instance"] and rows["backend"] == "not running"


@windows_only
def test_second_launch_reuses_the_running_instance(tmp_path, monkeypatch):
    first = _launcher(tmp_path, 0, monkeypatch)
    first.window = "app"
    opened: list[tuple[int, str, bool]] = []
    monkeypatch.setattr(run, "open_app_window",
                        lambda root, port, token, out, job=None: opened.append((port, token, job is not None)))
    monkeypatch.setattr(run, "open_dashboard", lambda *a, **k: pytest.fail("not the app window"))
    result: dict[str, int] = {}

    def second_launch() -> None:
        second = _launcher(tmp_path, 0, monkeypatch, patch=False)
        second.window = "app"
        result["code"] = second.run()
        result["children"] = len(second.children)

    _until_ready(first, second_launch)
    assert first.run() == 0
    assert result == {"code": 0, "children": 0}                # nothing started twice
    # both launches open the app window on the first launcher's backend and token; only the
    # first one owns it (kill-on-close job), the second launch exits right away
    assert opened == [(first.state.components["backend"].port, first.token, True),
                      (first.state.components["backend"].port, first.token, False)]


# -- an update installed while the app runs --------------------------------------------------


def test_updated_since_looks_at_the_code_the_app_runs(tmp_path):
    started = time.time() - 100

    def write(name: str, age: float) -> None:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
        os.utime(path, (started - age, started - age))

    write("src/api/app.py", 10)
    write("frontend/src/App.tsx", 10)
    assert not core.updated_since(tmp_path, started)
    # written while the app runs, or not part of it
    for name in ("src/api/__pycache__/app.cpython-312.pyc", "tests/test_app.py", "docs/guide.md",
                 "frontend/src/__tests__/App.test.tsx", "frontend/dist/index.html", "data/jobs.db",
                 "config/profile.local.yaml"):
        write(name, -10)
    assert not core.updated_since(tmp_path, started)
    write("src/api/app.py", -10)
    assert core.updated_since(tmp_path, started)
    write("src/api/app.py", 10)
    write("frontend/src/App.tsx", -10)
    assert core.updated_since(tmp_path, started)


def _update(root: Path) -> None:
    """A source file newer than this process, which plays the running launcher."""
    (root / "src").mkdir()
    (root / "src" / "new.py").write_text("", encoding="utf-8")


def _second_launch(tmp_path: Path, monkeypatch, *, answer: bool | None, window: str = "app",
                   ) -> tuple[run.Launcher, run.Launcher, list[str], list[tuple[str, bool]], int]:
    """Run a launcher, then a second one while it runs; ``answer``: to the offer (None: no offer
    expected). Returns both, what the second one wrote, the windows opened and its exit code."""
    first = _launcher(tmp_path, 0, monkeypatch)
    second = _launcher(tmp_path, 0, monkeypatch, patch=False)
    first.window = second.window = window
    second.handle_signals = False                              # it runs in a thread here
    lines: list[str] = []
    second.out = lines.append  # type: ignore[assignment]
    opened: list[tuple[str, bool]] = []
    monkeypatch.setattr(run, "open_app_window",
                        lambda root, port, token, out, job=None: opened.append((token, job is not None)))
    monkeypatch.setattr(run, "ask_restart", lambda busy: pytest.fail("offered a restart")
                        if answer is None else answer)
    codes: list[int] = []

    def launch() -> None:
        _until_ready(second)
        codes.append(second.run())

    worker = _until_ready(first, launch)
    assert first.run() == 0
    worker.join(60)
    assert len(codes) == 1
    return first, second, lines, opened, codes[0]


@windows_only
def test_second_launch_after_an_update_restarts_the_app_when_accepted(tmp_path, monkeypatch):
    _update(tmp_path)
    first, second, lines, opened, code = _second_launch(tmp_path, monkeypatch, answer=True)
    assert code == 0
    assert any("Restarting" in line for line in lines)
    assert "[ok] backend ready" in lines                       # its own backend, not the old one
    assert opened == [(first.token, True), (second.token, True)]


@windows_only
def test_second_launch_after_an_update_opens_the_running_app_when_declined(tmp_path, monkeypatch):
    _update(tmp_path)
    first, _second, lines, opened, code = _second_launch(tmp_path, monkeypatch, answer=False)
    assert code == 0
    assert "[ok] backend ready" not in lines
    assert opened == [(first.token, True), (first.token, False)]


@windows_only
def test_no_restart_is_offered_without_an_update_or_without_a_window(tmp_path, monkeypatch):
    for name, window in (("same", "app"), ("sign-in", "none")):
        root = tmp_path / name
        root.mkdir()
        if window == "none":                                   # the sign-in shortcut asks nothing
            _update(root)
        assert _second_launch(root, monkeypatch, answer=None, window=window)[-1] == 0


@windows_only
def test_no_restart_is_offered_while_dev_mode_runs(tmp_path, monkeypatch):
    _update(tmp_path)
    save = core.State.save
    monkeypatch.setattr(core.State, "save", lambda self, path: (setattr(self, "mode", "dev"), save(self, path)))
    assert _second_launch(tmp_path, monkeypatch, answer=None)[-1] == 0


@pytest.mark.parametrize(("run_on", "scan_on", "busy"), [
    (False, False, False), (True, False, True), (False, True, True), (None, False, True)])
def test_a_running_search_or_scan_is_known_before_offering(server, run_on, scan_on, busy):
    pages = {"/api/hellowork/status": (200, json.dumps({"is_scanning": scan_on}).encode())}
    if run_on is not None:                                     # None: no answer, so it may be busy
        pages["/api/dashboard"] = (200, json.dumps({"is_running": run_on}).encode())
    assert run.may_be_busy(f"http://127.0.0.1:{server(pages).port}") is busy


@windows_only
def test_a_restart_waits_for_the_old_window_to_close(tmp_path, monkeypatch):
    # opened too early, the new window would only focus the old one, which is about to close
    old = StopEvent(run.window_event_name(tmp_path))
    assert old.create()
    launcher = _launcher(tmp_path, 0, monkeypatch)
    threading.Timer(1.0, old.close).start()
    begun = time.monotonic()
    launcher._wait_for_old_window()
    assert not StopEvent(run.window_event_name(tmp_path)).exists()
    assert time.monotonic() - begun < 10


def test_window_none_and_browser_open_no_app_window(tmp_path, monkeypatch):
    launcher = _launcher(tmp_path, 0, monkeypatch)
    launcher.port = 51234
    monkeypatch.setattr(run, "open_app_window", lambda *a, **k: pytest.fail("app window opened"))
    seen: list[tuple[str, str]] = []
    monkeypatch.setattr(run, "open_dashboard", lambda url, window, out: seen.append((url, window)))
    for window in ("browser", "none"):
        launcher.window = window
        launcher.open_window()
    assert seen == [("http://127.0.0.1:51234", "browser"), ("http://127.0.0.1:51234", "none")]


@windows_only
def test_second_launch_never_connects_to_a_foreign_process_on_the_lock_port(tmp_path, monkeypatch, server):
    # a running instance's lock names a port where something answers with ANOTHER token
    impostor = server({"/api/health": (200, json.dumps({"app": core.APP_ID,
                                                        "instance_token": "not-yours"}).encode())})
    settings = Settings(root=tmp_path)
    core.Instance(pid=os.getpid(), created=process_creation_time(os.getpid()), port=impostor.port,
                  instance_token="the-real-token", install_path=str(tmp_path), version="").save(settings)
    owner = StopEvent(settings.stop_event_name)               # the running instance owns the event
    assert owner.create()
    try:
        launcher = _launcher(tmp_path, 0, monkeypatch)
        monkeypatch.setattr(run, "open_dashboard", lambda *a, **k: pytest.fail("connected to a foreign process"))
        lines: list[str] = []
        launcher.out = lines.append  # type: ignore[assignment]
        assert launcher.run() == 1
        assert any("not connecting" in line for line in lines)
        assert launcher.children == {}
    finally:
        owner.close()


def test_launcher_never_connects_to_a_backend_it_did_not_start(tmp_path, monkeypatch, server):
    # another copy of the app (a terminal, the startup task, another install) on the fixed port:
    # it does not return our instance token, so it is refused, and left running
    external = server({"/api/health": (200, json.dumps({"app": core.APP_ID}).encode())})
    launcher = _launcher(tmp_path, external.port, monkeypatch)
    lines: list[str] = []
    launcher.out = lines.append  # type: ignore[assignment]
    assert launcher.run() == 1
    assert launcher.children == {}
    assert any("another copy" in line and "not connecting" in line for line in lines)
    assert core.probe_backend(external.port) is Backend.OURS  # not ours to stop


def test_launcher_refuses_port_held_by_another_program(tmp_path, monkeypatch, server):
    other = server({"/api/health": (200, b'{"hello": "world"}')})
    launcher = _launcher(tmp_path, other.port, monkeypatch)
    assert launcher.run() == 1
    assert launcher.children == {}


def test_launcher_reports_backend_crash_at_startup(tmp_path, monkeypatch):
    launcher = _launcher(tmp_path, free_port(), monkeypatch)
    monkeypatch.setattr(core, "backend_command",
                        lambda python, p, reload=False: [python, "-c", "print('boom'); raise SystemExit(3)"])
    lines: list[str] = []
    launcher.out = lambda line="": lines.append(line)  # type: ignore[assignment]
    assert launcher.run() == 1
    assert any("exited during startup (code 3)" in line for line in lines)
    assert any("boom" in line for line in lines)


def test_stop_requested_while_backend_starts_is_a_clean_exit(tmp_path, monkeypatch):
    """Ctrl+C or closing the window before the backend is ready is not a failure:
    exit code 0 (so FindYourJob.cmd does not pause), and the child is still stopped."""
    launcher = _launcher(tmp_path, free_port(), monkeypatch)
    monkeypatch.setattr(core, "backend_command",  # starts, never answers
                        lambda python, p, reload=False: [python, "-c", "import time; time.sleep(60)"])
    seen: dict[str, int] = {}

    def stop_once_spawned() -> None:
        deadline = time.monotonic() + 30
        while "backend" not in launcher.children and time.monotonic() < deadline:
            time.sleep(0.05)
        seen["pid"] = launcher.children["backend"].pid
        launcher.stop_requested = True

    threading.Thread(target=stop_once_spawned, daemon=True).start()
    assert launcher.run() == 0
    assert not process_alive(seen["pid"], None)
    assert not launcher.s.state_file.exists()


@windows_only
def test_stop_command_stops_a_running_launcher(tmp_path, monkeypatch):
    port = free_port()
    launcher = _launcher(tmp_path, port, monkeypatch)
    result: dict[str, int] = {}

    def stop_when_ready() -> None:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and core.probe_backend(port, timeout_s=0.5) is not Backend.OURS:
            time.sleep(0.2)
        result["stop"] = run.cmd_stop(launcher.s, run.Output(None), timeout_s=30)

    t = threading.Thread(target=stop_when_ready, daemon=True)
    t.start()
    assert launcher.run() == 0
    t.join(timeout=40)
    assert result.get("stop") == 0
    assert core.probe_backend(port, timeout_s=0.5) is Backend.FREE


def test_status_lists_every_component(tmp_path):
    settings = Settings(root=tmp_path, backend_port=free_port())
    rows = {name: text for _level, name, text in run.status_lines(settings)}
    assert set(rows) >= {"backend", "dashboard"}
    assert rows["backend"] == "not running"


def test_shortcut_command_builds_no_script_from_paths(monkeypatch, tmp_path):
    if not IS_WINDOWS:
        pytest.skip("Windows shortcuts")
    calls: list[tuple[list[str], dict[str, str]]] = []

    def fake_run(cmd, env, **kwargs):
        calls.append((cmd, env))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(run.subprocess, "run", fake_run)
    monkeypatch.setattr(run, "shortcut_paths", lambda: {"start-menu": tmp_path / "x" / "a'b.lnk"})
    settings = Settings(root=tmp_path / "with space & 'quote'")
    assert run.cmd_shortcut(settings, run.Output(None), "start-menu", remove=False) == 0
    cmd, env = calls[0]
    assert "quote" not in " ".join(cmd)  # paths only ever reach PowerShell as env vars
    assert env["FYJ_TARGET"].endswith("FindYourJob.cmd")


def test_port_open_but_silent_gets_a_grace_period(tmp_path, monkeypatch):
    launcher = _launcher(tmp_path, free_port(), monkeypatch)
    answers = iter([Backend.STARTING, Backend.STARTING])
    monkeypatch.setattr(core, "probe_backend",
                        lambda port, timeout_s=2.0, token=None: next(answers, Backend.OTHER))
    lines: list[str] = []
    launcher.out = lines.append  # type: ignore[assignment]
    assert launcher.run() == 1
    assert launcher.children == {}  # waited for it to answer, then refused what answered
    assert any("another copy" in line for line in lines)


def test_port_that_never_answers_is_refused(tmp_path, monkeypatch):
    launcher = _launcher(tmp_path, free_port(), monkeypatch)
    monkeypatch.setattr(run, "STARTING_GRACE_S", 1.0)
    monkeypatch.setattr(core, "probe_backend", lambda port, timeout_s=2.0, token=None: Backend.STARTING)
    assert launcher.run() == 1


@pytest.mark.parametrize("mode,dev_server", [("dev", "1"), ("start", None)])
def test_only_dev_mode_lets_the_backend_allow_the_dev_server(tmp_path, monkeypatch, mode, dev_server):
    """FYJ_DEV_SERVER reaches the backend in dev mode only, even if the launcher inherited it."""
    monkeypatch.setenv(core.DEV_SERVER_ENV, "1")
    envs: list[dict[str, str]] = []

    class _Proc:
        def poll(self):
            return None

    settings = Settings(root=tmp_path, backend_port=free_port(), startup_timeout_s=1)
    launcher = run.Launcher(settings, run.Output(None), mode=mode, window="none")
    monkeypatch.setattr(launcher, "_spawn", lambda name, cmd, cwd, port, env: envs.append(env) or _Proc())
    monkeypatch.setattr(launcher, "_wait_until", lambda *a, **k: False)
    assert launcher._ensure_backend() is False
    assert envs and envs[0].get(core.DEV_SERVER_ENV) == dev_server


def test_startup_shortcut_runs_the_tray_and_collects(monkeypatch, tmp_path):
    from src.launcher.__main__ import parse

    if not IS_WINDOWS:
        pytest.skip("Windows shortcuts")
    calls: list[dict[str, str]] = []
    monkeypatch.setattr(run.subprocess, "run", lambda cmd, env, **_k: (
        calls.append(env) or subprocess.CompletedProcess(cmd, 0, "", "")))
    link = tmp_path / "Startup" / "app.lnk"
    monkeypatch.setattr(run, "shortcut_paths", lambda: {"startup": link})
    pythonw = tmp_path / "runtime" / "pythonw.exe"
    monkeypatch.setattr(run.sys, "executable", str(tmp_path / "nowhere" / "python.exe"))
    settings = Settings(root=tmp_path)
    assert run.cmd_shortcut(settings, run.Output(None), "startup", remove=False) == 1  # no pythonw
    assert calls == []

    pythonw.parent.mkdir()
    pythonw.touch()
    assert run.cmd_shortcut(settings, run.Output(None), "startup", remove=False) == 0
    assert (calls[0]["FYJ_TARGET"], calls[0]["FYJ_DIR"]) == (str(pythonw), str(tmp_path))
    args = parse(calls[0]["FYJ_ARGS"].removeprefix("-m src.launcher ").split())
    assert (args.command, args.window, args.collect) == ("tray", "none", True)

    link.touch()
    assert run.cmd_shortcut(settings, run.Output(None), "startup", remove=True) == 0
    assert not link.exists()
