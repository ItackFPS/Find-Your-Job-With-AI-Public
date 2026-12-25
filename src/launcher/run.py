"""Start, watch and stop the application's processes; report their state.

Ownership rule: the launcher stops only what it started itself (children in its
kill-on-close job). A backend that was already running — the Task Scheduler
startup tasks, a terminal — is reused and reported as "external", never stopped.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import webbrowser
from collections.abc import Callable
from typing import Any
from datetime import datetime
from pathlib import Path

from src.launcher import core
from src.launcher.core import Backend, Level, Settings
from src.launcher.window import open_app_window, window_event_name
from src.launcher.winproc import (
    IS_WINDOWS,
    JobObject,
    StopEvent,
    process_alive,
    process_creation_time,
    STOP_EVENT_ENV,
    request_graceful_stop,
    ticks_to_epoch,
)

MARK = {Level.OK: "[ok]", Level.INFO: "[..]", Level.WARN: "[!!]", Level.ERROR: "[XX]"}
GRACEFUL_STOP_S = 20.0
# a launch while the previous launcher is still stopping waits for it, then starts the app
STOPPING_WAIT_S = GRACEFUL_STOP_S + 40.0
# after a restart, how long the previous instance's window may take to notice and close (window.show)
OLD_WINDOW_WAIT_S = 30.0
STARTING_GRACE_S = 30.0  # how long a port that is open but silent may take to answer


class Output:
    """Console lines, mirrored to logs/launcher/launcher.log (no secrets are ever printed)."""

    def __init__(self, log_path: Path | None) -> None:
        self.log_path = log_path

    def __call__(self, line: str = "") -> None:
        if sys.stdout is not None:  # None under pythonw (the tray app): the log is enough
            print(line, flush=True)
        if self.log_path is None:
            return
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now().isoformat(timespec='seconds')} {line}\n")
        except OSError:
            pass


def print_checks(out: Output, checks: list[core.Check]) -> None:
    for c in checks:
        out(f"  {MARK[c.level]} {c.name:<10} {c.message}")
        if c.fix and c.level >= Level.WARN:
            out(f"       fix: {c.fix}")


# -- status ------------------------------------------------------------------------------------


def _owned_alive(state: core.State | None, name: str) -> core.Owned | None:
    if state is None or name not in state.components:
        return None
    owned = state.components[name]
    return owned if process_alive(owned.pid, owned.created) else None


def status_lines(settings: Settings) -> list[tuple[Level, str, str]]:
    state = core.State.load(settings.state_file)
    if state and not process_alive(state.launcher_pid, state.launcher_created):
        state = None  # left over from a launcher that was killed: its children died with it
    rows: list[tuple[Level, str, str]] = []

    instance = core.Instance.load(settings.instance_file)
    if instance is not None and not process_alive(instance.pid, instance.created):
        rows.append((Level.INFO, "instance",
                     f"stale lock left by pid {instance.pid} (it is recovered at the next start)"))
        instance = None
    port = settings.backend_port if settings.fixed_port else (instance.port if instance else 0)
    if not port:
        rows.append((Level.INFO, "backend", "not running"))
    else:
        url = f"http://{core.LOOPBACK}:{port}"
        backend = core.probe_backend(port, token=instance.instance_token if instance else None)
        owned = _owned_alive(state, "backend")
        if backend is Backend.OURS:
            who = (f"started by the launcher, pid {owned.pid}" if owned else
                   "started outside the launcher, e.g. by the FindYourJobWithAI_Backend startup task")
            rows.append((Level.OK, "backend", f"running at {url} ({who})"))
        elif backend is Backend.STARTING:
            rows.append((Level.INFO, "backend", f"port {port} open, not answering yet"))
        elif backend is Backend.OTHER:
            rows.append((Level.ERROR, "backend", f"port {port} answers as another copy of this app, "
                         "not the instance this folder started: not connecting to it"))
        elif backend is Backend.FOREIGN:
            rows.append((Level.ERROR, "backend", f"port {port} is used by another program"))
        else:
            rows.append((Level.INFO, "backend", "not running"))

    fe = core.frontend_state(settings.root)
    if fe.built:
        rows.append((Level.WARN if fe.stale else Level.OK, "dashboard",
                     "built, older than its sources" if fe.stale else "built, up to date"))
    else:
        rows.append((Level.WARN, "dashboard", "not built"))

    if state is not None:
        rows.append((Level.INFO, "launcher", f"running ({state.mode} mode, pid {state.launcher_pid})"))
    return rows


def cmd_status(settings: Settings, out: Output) -> int:
    out(f"{core.APP_TITLE} -- status")
    for level, name, text in status_lines(settings):
        out(f"  {MARK[level]} {name:<10} {text}")
    return 0


def cmd_stop(settings: Settings, out: Output, timeout_s: float = 60.0) -> int:
    event = StopEvent(settings.stop_event_name)
    if not event.signal_existing():
        out("No launcher is running for this folder; nothing to stop.")
        if settings.fixed_port and core.probe_backend(settings.backend_port) is Backend.OURS:
            out("The backend is running, but it was not started by the launcher (for example the")
            out("FindYourJobWithAI_Backend startup task). The launcher never stops processes it")
            out("did not start: use Task Scheduler, or schtasks /Delete /TN FindYourJobWithAI_Backend /F.")
        return 0
    out("Stop requested; waiting for the launcher to shut its services down ...")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = core.State.load(settings.state_file)
        if state is None or not process_alive(state.launcher_pid, state.launcher_created):
            out("Stopped.")
            return 0
        time.sleep(0.5)
    out("The launcher did not stop in time; close its window to stop everything it started.")
    return 1


# -- start / dev -------------------------------------------------------------------------------


def find_app_browser() -> str | None:
    """Edge or Chrome, for a chrome-less ``--app`` window; None if neither is found."""
    if sys.platform != "win32":
        return None
    import winreg

    for exe in ("msedge.exe", "chrome.exe"):
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    path = winreg.QueryValue(k, None)
            except OSError:
                continue
            if path and Path(path.strip('"')).is_file():
                return path.strip('"')
    return None


def open_dashboard(url: str, window: str, out: Output) -> None:
    if window == "none":
        return
    browser = find_app_browser() if window == "app" else None
    if browser:
        subprocess.Popen([browser, f"--app={url}"], stdin=subprocess.DEVNULL,  # noqa: S603
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    else:
        webbrowser.open(url)
    out(f"Dashboard: {url}")


def may_be_busy(url: str) -> bool:
    """True while a search or a HelloWork scan runs, or when the backend does not say."""
    for path, key in (("/api/dashboard", "is_running"), ("/api/hellowork/status", "is_scanning")):
        result = core.http_get(f"{url}{path}", timeout_s=15.0, max_bytes=1_000_000)
        try:
            if result is None or result[0] != 200 or json.loads(result[1])[key]:
                return True
        except (ValueError, KeyError, TypeError):
            return True
    return False


def ask_restart(busy: bool) -> bool:
    """A Windows Yes/No box: restart the running app to use the update? No if it cannot be shown."""
    if sys.platform != "win32":
        return False
    import ctypes

    message = (f"{core.APP_TITLE} was updated, but the running app is still the previous version.\n\n"
               "Restart it now to use the update?")
    # Yes/No, question icon, foreground, topmost
    flags = 0x4 | 0x20 | 0x10000 | 0x40000
    if busy:
        message += "\n\nA search or a scan may be running: restarting now would interrupt it."
        flags |= 0x100  # No is the default button
    return bool(ctypes.windll.user32.MessageBoxW(None, message, core.APP_TITLE, flags) == 6)  # IDYES


class Launcher:
    def __init__(self, settings: Settings, out: Output, *, mode: str,
                 window: str, reload: bool = False, handle_signals: bool = True,
                 backend_restarts: int = 0) -> None:
        self.s = settings
        # The tray app runs the launcher in a worker thread, where signal handlers
        # cannot be installed; it stops it with request_stop() instead.
        self.handle_signals = handle_signals
        # How many times a backend that crashes is started again (the tray app: 1).
        self.backend_restarts = backend_restarts
        self.notify: Callable[[str], None] = lambda _message: None
        self._stop_events: dict[str, str] = {}  # child name -> its graceful-stop event
        self.out = out
        self.mode = mode
        self.window = window
        self.reload = reload
        self.job: JobObject | None = None
        self.children: dict[str, subprocess.Popen[bytes]] = {}
        self.event = StopEvent(settings.stop_event_name)
        self.stop_requested = False
        self.graceful_stop_s = GRACEFUL_STOP_S
        self._previous_handlers: dict[int, Any] = {}
        self.state = core.State(launcher_pid=os.getpid(),
                                launcher_created=process_creation_time(os.getpid()),
                                mode=mode)
        # This instance's token (never printed) and its backend's live port, once it answers.
        self.token = core.new_instance_token()
        self.port: int | None = None
        self.instance: core.Instance | None = None  # the running instance a second launch found
        self._lock_written = False
        self._replaces_instance = False  # this launch stopped a running instance to replace it

    @property
    def backend_url(self) -> str | None:
        """The verified backend's URL: ours once it answered with our token, or the running
        instance's (a second launch). None while there is none."""
        if self.port is not None:
            return f"http://{core.LOOPBACK}:{self.port}"
        return self.instance.url if self.instance is not None else None

    # ---- lifecycle

    def request_stop(self) -> None:
        """Stop everything this launcher started (thread-safe; the tray's Quit)."""
        self.stop_requested = True

    def open_window(self) -> None:
        """Show the dashboard. ``--window app`` (the default) outside dev mode: the app's own
        window process (src/launcher/window.py, pywebview on WebView2, with the Edge/Chrome
        ``--app`` window as its fallback), focused if already open. Started by this launcher, it
        joins the kill-on-close job, so Quit closes it; closing it stops nothing else."""
        if self.window == "app" and self.mode != "dev":
            if self.port is not None:
                open_app_window(self.s.root, self.port, self.token, self.out, job=self.job)
                return
            if self.instance is not None:
                open_app_window(self.s.root, self.instance.port, self.instance.instance_token, self.out)
                return
        open_dashboard(self._dashboard_url(), self.window, self.out)

    def _update_waiting(self, instance: core.Instance) -> bool:
        """True when the running instance started before the last update. Never for a launch that
        opens no window (at sign-in, nobody is there to answer) nor around dev mode."""
        if self.window == "none" or self.mode == "dev" or instance.created is None:
            return False
        state = core.State.load(self.s.state_file)
        if state is not None and state.mode == "dev":
            return False
        return core.updated_since(self.s.root, ticks_to_epoch(instance.created))

    def _stop_to_restart(self, instance: core.Instance) -> bool:
        """Ask ``instance`` to stop, like ``FindYourJob.cmd stop``. False when another launch
        replaced it while the question was open: that one is up to date and is left running."""
        if core.Instance.load(self.s.instance_file) != instance and self.event.exists() \
                and not self.event.owner_stopping():
            return False
        self.out("Restarting the app to use the update ...")
        self.event.signal_existing()
        self._replaces_instance = True
        return True

    def _wait_for_old_window(self) -> None:
        """The stopped instance's window closes by itself within seconds; until then, opening ours
        would only bring that one forward."""
        window = StopEvent(window_event_name(self.s.root))
        deadline = time.monotonic() + OLD_WINDOW_WAIT_S
        while window.exists() and time.monotonic() < deadline and not self.stop_requested:
            time.sleep(0.5)

    def _open_running_instance(self) -> int | None:
        """A second launch: open the running instance's window, once its backend has proved
        (by returning the token from the lock file) that it is that instance. After an update,
        offer to restart it first; None when accepted: this launch then starts the app."""
        deadline = time.monotonic() + self.s.startup_timeout_s
        reason = ""
        asked = False
        while not self.stop_requested:
            instance = core.Instance.load(self.s.instance_file)
            if instance is not None and process_alive(instance.pid, instance.created):
                verdict = core.probe_backend(instance.port, token=instance.instance_token)
                if verdict is Backend.OURS:
                    if not asked and self._update_waiting(instance):
                        asked = True
                        if ask_restart(may_be_busy(instance.url)) and self._stop_to_restart(instance):
                            return None
                        continue  # the question may have stayed open for long: check again
                    self.instance = instance
                    self.out("The app is already running; opening the dashboard.")
                    # Opened right after the check, nothing in between. Checking again would not
                    # close the gap for a browser (or Edge --app): it connects on its own, later,
                    # and cannot be given the token. The app's own window process verifies the
                    # token itself before it loads anything, and keeps watching it (window.py).
                    self.open_window()
                    return 0
                if verdict in (Backend.OTHER, Backend.FOREIGN):
                    reason = (f"port {instance.port} does not answer as the running instance "
                              f"({verdict.value}); not connecting to it")
                    break
                reason = "its backend is not answering yet"
            else:
                reason = "it has not finished starting"  # no lock yet, or its owner just exited
            if time.monotonic() > deadline:
                break
            time.sleep(0.5)
        self.out(f"[XX] The app is already running, but {reason}. Try again in a moment, or run "
                 "'FindYourJob.cmd status'.")
        return 1

    def _recover_stale_lock(self) -> None:
        """We own the single-instance event, so a lock left on disk belongs to a launcher that
        died without cleaning up (its backend died with it: kill-on-close job)."""
        stale = core.Instance.load(self.s.instance_file)
        if stale is None and not self.s.instance_file.exists():
            return
        who = f"pid {stale.pid}" if stale else "an unreadable lock"
        self.out(f"Recovered a stale instance lock ({who}).")
        core.Instance.remove(self.s)

    def run(self, on_ready: Callable[[], None] | None = None) -> int:
        out = self.out
        out(f"{core.APP_TITLE} -- starting ({self.mode} mode)")
        checks = core.prerequisite_checks(self.s.root)
        if self.mode == "dev":  # the dev server replaces the build
            checks = [c for c in checks if c.name != "dashboard"]
        print_checks(out, checks)
        if any(c.level is Level.ERROR for c in checks):
            out("")
            out("Cannot start: fix the [XX] items above, then run this again.")
            return 2
        if not self.event.create():
            if not self.event.owner_stopping():
                code = self._open_running_instance()
                if code is not None:
                    return code
            # Stop, then Start at once: opening the dashboard now would show a backend about to exit
            out("The app is still stopping; starting it again once it has stopped ...")
            deadline = time.monotonic() + STOPPING_WAIT_S
            while not self.event.create():
                if time.monotonic() > deadline:
                    out(f"It has not stopped after {STOPPING_WAIT_S:.0f}s; try again in a moment.")
                    return 1
                time.sleep(0.5)
        if self.handle_signals:
            self._install_signal_handlers()
        self._recover_stale_lock()
        self.state.save(self.s.state_file)
        self.job = JobObject()
        try:
            code = self._start_all()
            if code == 0:
                if on_ready is not None:
                    on_ready()
                code = self._watch()
            elif self.stop_requested:
                code = 0  # stopped while starting (Ctrl+C, window closed): not a failure
            return code
        except KeyboardInterrupt:
            return 0
        finally:
            self.shutdown()

    def _start_all(self) -> int:
        if self.mode == "start" and not self._ensure_frontend():
            return 1
        if not self._ensure_backend():
            return 1
        if self.mode == "dev" and not self._start_vite():
            return 1
        if self._replaces_instance and self.window == "app":
            self._wait_for_old_window()
        self.open_window()
        self.out("")
        for level, name, text in status_lines(self.s):
            self.out(f"  {MARK[level]} {name:<10} {text}")
        self.out("")
        self.out(f"Logs: {self.s.logs_dir}  (backend log: {self.s.root / 'logs' / 'backend'})")
        self.out("Press Ctrl+C, close this window, or run 'FindYourJob.cmd stop' to stop "
                 "everything this window started.")
        return 0

    def _watch(self) -> int:
        while not self.stop_requested:
            if self.event.wait(1.0):
                self.out("Stop requested.")
                return 0
            for name, proc in list(self.children.items()):
                if proc.poll() is None:
                    continue
                del self.children[name]
                self.out(f"[!!] {name} exited unexpectedly (code {proc.returncode}). Last log lines:")
                for line in core.log_tail(self._log(name)):
                    self.out(f"     {line}")
                if name == "backend":
                    if self.backend_restarts > 0 and not self.stop_requested:
                        self.backend_restarts -= 1
                        self.out("Starting the backend again ...")
                        if self._ensure_backend():
                            self.notify("The app's background service stopped unexpectedly "
                                        "and was restarted.")
                            continue
                    self.notify("The app's background service stopped. See the logs folder.")
                    self.out("The dashboard cannot work without the backend; stopping.")
                    return 1
        return 0

    def shutdown(self) -> None:
        # reverse start order: the dev server before the backend it calls
        for name in reversed(list(self.children)):
            proc = self.children[name]
            if proc.poll() is not None:
                continue
            self.out(f"Stopping {name} ...")
            request_graceful_stop(proc, self._stop_events.get(name))
            try:
                proc.wait(timeout=self.graceful_stop_s)
            except subprocess.TimeoutExpired:
                self.out(f"[!!] {name} did not stop within {self.graceful_stop_s:.0f}s; terminating it.")
                proc.kill()
        if self.job is not None:
            self.job.terminate_all()
            self.job.close()
            self.job = None
        self.children.clear()
        try:
            self.s.state_file.unlink()
        except OSError:
            pass
        if self._lock_written:  # the lock is ours only once our backend answered
            core.Instance.remove(self.s)
            self._lock_written = False
        self.port = None
        self.event.close()
        self._restore_signal_handlers()

    # ---- components

    def _ensure_frontend(self) -> bool:
        fe = core.frontend_state(self.s.root)
        if fe.built and not fe.stale:
            return True
        if not fe.can_build:
            if fe.built:
                self.out("[!!] dashboard build is out of date and cannot be rebuilt here; using it anyway.")
                return True
            return False  # reported by the prerequisite checks
        assert fe.node is not None
        self.out("Building the dashboard (frontend/dist) ...")
        proc = self._spawn("frontend-build", core.frontend_build_command(self.s.root, fe.node),
                           cwd=self.s.root / "frontend", own=False)
        try:
            code = proc.wait(timeout=600)
        except subprocess.TimeoutExpired:
            proc.kill()
            code = -1
        if code == 0:
            self.out("[ok] dashboard built")
            return True
        self.out(f"[XX] dashboard build failed (code {code}). Last log lines:")
        for line in core.log_tail(self._log("frontend-build")):
            self.out(f"     {line}")
        if fe.built:
            self.out("     continuing with the previous build")
            return True
        return False

    def _ensure_backend(self, prefer_port: int | None = None) -> bool:
        """Start our backend and wait until it answers with this instance's token.

        Nothing that does not return the token is ever connected to: on a fixed port, a
        backend already there (another copy of the app, or one started outside this
        launcher) is refused like any other program. A dynamic port is picked free just
        before uvicorn binds it; if another program takes it in between, another is tried."""
        self.port = None
        attempts = 1 if self.s.fixed_port else 3
        for attempt in range(attempts):
            if self.s.fixed_port:
                port = self.s.backend_port
            elif attempt == 0 and prefer_port and not core.port_in_use(prefer_port):
                port = prefer_port      # a restart keeps its port: the open dashboard keeps working
            else:
                port = core.free_port()
            if self.s.fixed_port and not self._fixed_port_free(port):
                return False
            url = f"http://{core.LOOPBACK}:{port}"
            self.out(f"Starting the backend on {url} ...")
            cmd = core.backend_command(sys.executable, port, reload=self.reload)
            env = _environ()
            env[core.INSTANCE_TOKEN_ENV] = self.token
            env.pop(core.DEV_SERVER_ENV, None)
            if self.mode == "dev":
                env[core.DEV_SERVER_ENV] = "1"
            proc = self._spawn("backend", cmd, cwd=self.s.root, port=port, env=env)
            # Only our child knows the token, so the answer proves it is ours.
            port_taken = lambda: not self.s.fixed_port and core.port_in_use(port)  # noqa: E731
            ok = self._wait_until(lambda: core.probe_backend(port, token=self.token) is Backend.OURS,
                                  "backend", proc, self.s.startup_timeout_s, exit_explained=port_taken)
            if ok and proc.poll() is None:
                self._write_instance(port)  # before self.port: whoever sees the port finds the lock
                self.port = port
                self.out("[ok] backend ready")
                return True
            if proc.poll() is not None and port_taken() and not self.stop_requested:
                self.state.components.pop("backend", None)
                self.state.save(self.s.state_file)
                self.out(f"     port {port} was taken by another program meanwhile; trying another")
                continue
            return False
        self.out("[XX] could not find a free port for the backend.")
        return False

    def _fixed_port_free(self, port: int) -> bool:
        state = core.probe_backend(port, token=self.token)
        deadline = time.monotonic() + STARTING_GRACE_S
        while state is Backend.STARTING and time.monotonic() < deadline:
            time.sleep(0.5)  # a server that has just bound the port answers soon
            state = core.probe_backend(port, token=self.token)
        if state is Backend.FREE:
            return True
        if state is Backend.OTHER:
            self.out(f"[XX] port {port} is used by another copy of {core.APP_TITLE} that this "
                     "launcher did not start (another install, a terminal, or the startup task); "
                     "not connecting to it.")
        else:
            self.out(f"[XX] port {port} is already used by another program.")
        self.out("     fix: stop that program, or choose another port: "
                 f"FindYourJob.cmd --port {port + 1} (or remove FYJ_PORT to pick a free one)")
        return False

    def _write_instance(self, port: int) -> None:
        answer = core.health(port) or {}
        instance = core.Instance(pid=self.state.launcher_pid, created=self.state.launcher_created,
                                 port=port, instance_token=self.token,
                                 install_path=str(self.s.root),
                                 version=str(answer.get("version", "")))
        try:
            self._lock_written = True
            instance.save(self.s)
        except OSError as exc:  # a second launch then cannot find us: say so, keep running
            self.out(f"[!!] could not write the instance lock {self.s.instance_file}: {exc}")

    def _start_vite(self) -> bool:
        fe = core.frontend_state(self.s.root)
        if not fe.can_build or fe.node is None:
            self.out("[XX] dev mode needs Node.js and the frontend packages.")
            self.out("     fix: cd frontend && npm ci")
            return False
        port = self.s.vite_port
        if core.port_in_use(port):
            self.out(f"[XX] port {port} (dev server) is already in use.")
            return False
        env = _environ()
        env["FYJ_API_URL"] = self.backend_url or self.s.backend_url
        self.out(f"Starting the dashboard dev server on http://{core.LOOPBACK}:{port} ...")
        proc = self._spawn("vite", core.vite_dev_command(self.s.root, fe.node, port),
                           cwd=self.s.root / "frontend", port=port, env=env)
        return self._wait_until(lambda: core.port_in_use(port), "vite", proc, 60.0)

    # ---- helpers

    def _dashboard_url(self) -> str:
        if self.mode == "dev":
            return f"http://{core.LOOPBACK}:{self.s.vite_port}"
        return self.backend_url or self.s.backend_url

    def _log(self, name: str) -> Path:
        return self.s.logs_dir / f"{name}.log"

    def _spawn(self, name: str, cmd: list[str], *, cwd: Path, port: int | None = None,
               env: dict[str, str] | None = None, own: bool = True) -> subprocess.Popen[bytes]:
        assert self.job is not None
        log = self._log(name)
        core.rotate_log(log)
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"\n===== {datetime.now().isoformat(timespec='seconds')} launcher: "
                    f"starting {name} =====\n")
        env = dict(env or _environ())
        stop_event = f"FindYourJobWithAI.stop.{os.getpid()}.{name}.{len(self._stop_events)}"
        env[STOP_EVENT_ENV] = stop_event
        proc = self.job.spawn(cmd, cwd=cwd, env=env, log_path=log)
        self._stop_events[name] = stop_event
        if own:
            self.children[name] = proc
            self.state.components[name] = core.Owned(proc.pid, process_creation_time(proc.pid), port)
            self.state.save(self.s.state_file)
        return proc

    def _wait_until(self, ready: Callable[[], bool], name: str, proc: subprocess.Popen[bytes],
                    timeout_s: float, fatal: bool = True,
                    exit_explained: Callable[[], bool] | None = None) -> bool:
        """Wait for ``ready()``. If the child exits first, report it with its last log
        lines — unless ``exit_explained()`` says the exit is expected (caller handles it)."""
        deadline = time.monotonic() + timeout_s
        next_note = time.monotonic() + 15
        while time.monotonic() < deadline and not self.stop_requested:
            if proc.poll() is not None:
                if exit_explained is not None and exit_explained():
                    self.children.pop(name, None)
                    return False
                self.out(f"[{'XX' if fatal else '!!'}] {name} exited during startup "
                         f"(code {proc.returncode}). Last log lines:")
                for line in core.log_tail(self._log(name)):
                    self.out(f"     {line}")
                self.children.pop(name, None)
                return False
            if ready():
                return True
            if time.monotonic() > next_note:
                self.out(f"     still waiting for {name} ...")
                next_note = time.monotonic() + 15
            time.sleep(0.5)
        if not self.stop_requested:
            self.out(f"[{'XX' if fatal else '!!'}] {name} did not become ready within {timeout_s:.0f}s; "
                     f"see {self._log(name)}")
        return False

    def _install_signal_handlers(self) -> None:
        def request_stop(_signum: int, _frame: object) -> None:
            self.stop_requested = True

        # Window close / logoff / shutdown arrive as SIGBREAK on Windows.
        for name in ("SIGBREAK", "SIGTERM"):
            if hasattr(signal, name):
                sig = getattr(signal, name)
                self._previous_handlers[sig] = signal.signal(sig, request_stop)

    def _restore_signal_handlers(self) -> None:
        for sig, handler in self._previous_handlers.items():
            signal.signal(sig, handler)
        self._previous_handlers.clear()


def _environ() -> dict[str, str]:
    return dict(os.environ)


# -- shortcut ----------------------------------------------------------------------------------


def shortcut_paths() -> dict[str, Path]:
    appdata = Path(os.environ.get("APPDATA", ""))
    home = Path(os.environ.get("USERPROFILE", str(Path.home())))
    return {
        "start-menu": appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{core.APP_TITLE}.lnk",
        "desktop": home / "Desktop" / f"{core.APP_TITLE}.lnk",
        # Windows opens what is in this folder at sign-in (Task Manager > Startup apps lists it).
        "startup": appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        / f"{core.APP_TITLE}.lnk",
    }


# What the "startup" shortcut runs: the tray app, no window, asking for the day's scan (#365).
SIGN_IN_ARGUMENTS = "-m src.launcher tray --window none --collect"


def windowless_python(root: Path) -> Path:
    """pythonw.exe of the installed app, else of the environment running this command."""
    runtime = root / "runtime" / "pythonw.exe"
    return runtime if runtime.is_file() else Path(sys.executable).with_name("pythonw.exe")


def cmd_shortcut(settings: Settings, out: Output, where: str, remove: bool) -> int:
    """Create or remove a per-user shortcut (only when asked): to FindYourJob.cmd, or for
    ``startup`` to the tray app without a console, which collects the day's offers at sign-in."""
    if not IS_WINDOWS:
        out("Shortcuts are only supported on Windows.")
        return 2
    path = shortcut_paths()[where]
    if remove:
        try:
            path.unlink()
            out(f"Removed {path}")
        except FileNotFoundError:
            out(f"No shortcut at {path}")
        return 0
    target, arguments = settings.root / "FindYourJob.cmd", ""
    if where == "startup":
        target, arguments = windowless_python(settings.root), SIGN_IN_ARGUMENTS
        if not target.is_file():
            out(f"Could not create the shortcut: {target} does not exist.")
            return 1
    # Values travel as environment variables, never spliced into the script text.
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:FYJ_LNK);"
              "$s.TargetPath=$env:FYJ_TARGET;$s.Arguments=$env:FYJ_ARGS;"
              "$s.WorkingDirectory=$env:FYJ_DIR;"
              "$s.Description='Find Your Job With AI';$s.Save()")
    env = _environ()
    env.update(FYJ_LNK=str(path), FYJ_TARGET=str(target), FYJ_ARGS=arguments, FYJ_DIR=str(settings.root))
    path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(  # noqa: S603
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env=env, capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        out(f"Could not create the shortcut: {result.stderr.strip()}")
        return 1
    out(f"Created {path}")
    return 0
