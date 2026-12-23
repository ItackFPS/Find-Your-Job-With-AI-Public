"""``python -m src.launcher [start|tray|dev|status|stop|shortcut|autostart]`` — see ``--help``."""

from __future__ import annotations

import argparse
import dataclasses
import os
import sys

from src.launcher import core
from src.launcher.autostart import Autostart
from src.launcher.legacy_task import LegacyStartupTask
from src.launcher.run import Launcher, Output, cmd_shortcut, cmd_status, cmd_stop

COMMANDS = ("start", "tray", "dev", "status", "stop", "shortcut", "autostart", "window")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--port", type=int,
                        help="fixed backend port (default: FYJ_PORT; otherwise a free port chosen at "
                             "start, or 8000 in dev mode)")

    run = argparse.ArgumentParser(add_help=False, parents=[common])
    run.add_argument("--window", choices=("app", "browser", "none"), default="app",
                     help="open the dashboard in the app's own window (WebView2; falls back to an "
                          "Edge/Chrome app window, then the default browser), the default browser, "
                          "or not at all (default: app)")
    run.add_argument("--timeout", type=float, default=180.0,
                     help="seconds to wait for the backend to answer (default: 180)")

    p = argparse.ArgumentParser(
        prog="FindYourJob.cmd",
        description="Run Find Your Job With AI (backend + dashboard) from one window. "
                    "It stops only what it started. Without a command: start.",
    )
    sub = p.add_subparsers(dest="command")
    sub.add_parser("start", parents=[run],
                   help="build the dashboard if needed, start the backend, open the dashboard")
    tray = sub.add_parser("tray", parents=[run],
                          help="like start, but runs in the notification area with no console: closing "
                               "the dashboard keeps searches running; Quit from the tray icon stops them")
    tray.add_argument("--collect", action="store_true",
                      help="also collect the day's HelloWork offers, once a day (no search is "
                           "started); what the startup shortcut runs")
    dev = sub.add_parser("dev", parents=[run], help="backend + Vite dev server with hot reload")
    dev.add_argument("--reload", action="store_true",
                     help="also restart the backend on code changes (interrupts running scans)")
    sub.add_parser("status", parents=[common], help="show what is running; starts nothing")
    sub.add_parser("stop", parents=[common], help="ask the running launcher to stop what it started")
    sc = sub.add_parser("shortcut", parents=[common],
                        help="create (or --remove) a shortcut for your Windows account")
    sc.add_argument("--where", choices=("start-menu", "desktop", "startup"), default="start-menu",
                    help="startup: start in the notification area at Windows sign-in and collect "
                         "the day's HelloWork offers")
    sc.add_argument("--remove", action="store_true")
    au = sub.add_parser("autostart", parents=[common],
                        help="remove the Start with Windows entry an earlier version set "
                             "(the app no longer starts with Windows; used by the uninstaller)")
    au.add_argument("action", choices=("off",))
    win = sub.add_parser("window", help="the app window alone (started by the launcher and the tray; "
                                        "it reads the instance token from FYJ_INSTANCE_TOKEN)")
    win.add_argument("--port", type=int, required=True, help="the running instance's backend port")
    return p


def parse(argv: list[str]) -> argparse.Namespace:
    if not any(a in COMMANDS for a in argv) and not {"-h", "--help"} & set(argv):
        argv = ["start", *argv]
    return build_parser().parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse(list(sys.argv[1:] if argv is None else argv))
    root = core.project_root()
    os.chdir(root)  # the backend resolves logs/, data/ and config/ from here
    if args.command == "window":
        from src.launcher import window

        # out of the environment: WebView2 and anything else this process starts never inherit it
        token = os.environ.pop(core.INSTANCE_TOKEN_ENV, "")
        return window.window_main(root, args.port, token)
    settings = core.Settings.load(root, backend_port=args.port)
    if args.command == "dev" and not settings.fixed_port:
        # the Vite dev server's proxy defaults to 8000 (frontend/vite.config.ts)
        settings = dataclasses.replace(settings, backend_port=core.DEFAULT_BACKEND_PORT)
    if args.command in ("start", "dev", "tray"):
        settings = dataclasses.replace(settings, startup_timeout_s=args.timeout)
        out = Output(settings.logs_dir / "launcher.log")
        if args.command == "tray":
            from src.launcher.tray import TrayApp

            launcher = Launcher(settings, out, mode="start", window=args.window,
                                handle_signals=False, backend_restarts=1)
            return TrayApp(launcher, Autostart(root), legacy_task=LegacyStartupTask(),
                           collect=args.collect).run()
        return Launcher(settings, out, mode=args.command, window=args.window,
                        reload=getattr(args, "reload", False)).run()
    out = Output(None)
    if args.command == "autostart":
        return cmd_autostart(Autostart(root), args.action, out)
    if args.command == "status":
        return cmd_status(settings, out)
    if args.command == "stop":
        return cmd_stop(settings, out)
    return cmd_shortcut(settings, out, args.where, args.remove)


def cmd_autostart(autostart: Autostart, action: str, out: Output) -> int:
    if not autostart.supported:
        out("Start with Windows is only available in the installed Windows app."
            if sys.platform == "win32" else "Start with Windows is only available on Windows.")
        return 2
    if action == "off":
        autostart.disable()
    out(f"Start with Windows: {'on' if autostart.enabled() else 'off'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
