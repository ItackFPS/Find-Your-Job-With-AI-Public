# Running the app on Windows

`FindYourJob.cmd`, at the repository root, is the one entry point. Double-click it (or
pin a shortcut, see below): it checks the installation, builds the dashboard when its
sources changed, starts the backend, opens the dashboard, and stops everything it
started when you press **Ctrl+C** or close its window.

The window is the application's control panel: it shows each component's state and
where the logs are. The dashboard opens in the app's own window (pywebview on Microsoft
Edge WebView2, built into Windows 11), titled and iconed as the app. That window is a
separate process: closing it ends only the window, while the backend, its scheduler and
running scans continue (the tray icon's **Open** focuses or reopens it, **Pause scans**
stops a running scan at its next checkpoint and keeps the next ones from starting, **Resume
scans** continues the scan it paused, **Quit** stops everything). The window loads nothing until the backend has returned this
instance's token. Without pywebview or the WebView2 runtime it falls back to a chrome-less
Edge/Chrome window, then to your default browser.

Windows notifications from the tray app cover only the categories you opted into, stored in
`data\settings.json` (not in the profile) and changed through `PUT /api/settings/notifications`:
`strong_matches` (on: a search found offers rated "strong" or better), `search_failed` (on: a
search or a HelloWork scan failed), `source_paused` (off: a scan paused or hit a rate
limit) and `saved_expiring` (off; not available until saved offers carry an expiry date).

By default nothing runs on its own: no search or scan at start, no daily run, and the app does not
start with Windows (ADR 0037). To collect HelloWork when you sign in, see
[Collecting at sign-in](#collecting-at-sign-in). Without it there is no catch-up scan after a crash
or a reboot: the HelloWork scan that follows your next search continues from its last checkpoint without duplicating offers.

## Collecting at sign-in

```bat
FindYourJob.cmd shortcut --where startup            :: turn it on
FindYourJob.cmd shortcut --where startup --remove   :: turn it off
```

At Windows sign-in the app then starts in the notification area, with no window, and collects the
day's HelloWork offers (about 30 minutes, once a day). It starts no search: the offers wait on the PC
until you click "Lancer la recherche" (ADR 0038). A scan cut short by a shutdown continues at the
next sign-in, and a search you start pauses the scan until it ends. Double-clicking
`FindYourJob.cmd` opens the running app. **Quit** in the tray menu stops it until the next sign-in.
After updating a source checkout, open the app again and accept the restart it offers
(see [Updating](#installing-updating-uninstalling)).

## What runs, and who manages it

| Component | Role | Required? | What the launcher does |
|---|---|---|---|
| Backend (FastAPI, `src/api`) | API, pipeline runs, scanners, scheduler; serves the dashboard | yes | starts it on `127.0.0.1` at a free port chosen at start (`FYJ_PORT` fixes one); connects only to the backend that returns this instance's token |
| Dashboard (`frontend/dist`) | the web UI, built once with Vite | yes | rebuilds it when `frontend/` sources are newer than the build (needs Node.js and `frontend/node_modules`) |
| SQLite (`data/jobs.db`, `data/esco.db`) | all application data | yes | nothing: the backend opens and migrates it; the launcher never touches data |

**Ownership rule.** The launcher stops only processes it started itself. Every child it
starts is placed in a Windows *job object* with kill-on-close before its first
instruction runs, so if the launcher crashes or its window is closed, its children —
and anything they spawned — end with it. A backend that was already running (the
startup tasks below, a terminal, another tool) is reused and shown as "external", and is
never stopped. A second double-click while the app runs just opens the dashboard again,
unless the app was updated since it started: it then offers to restart.

## Commands

```bat
FindYourJob.cmd                  :: same as "start"
FindYourJob.cmd tray             :: the installed app's mode: no console, an icon in the
                                 ::   notification area; closing the dashboard keeps scans
                                 ::   running, Quit from the icon stops everything
FindYourJob.cmd autostart off    :: installed app only: remove the "start at sign-in" entry
                                 ::   an earlier version set (the tray also does it at start)
FindYourJob.cmd start --window browser   :: default browser instead of an app window
FindYourJob.cmd start --port 8100        :: a fixed backend port (or FYJ_PORT in .env);
                                 ::   default: a free port at each start (dev: 8000)
FindYourJob.cmd status           :: what is running and who owns it; starts nothing
FindYourJob.cmd stop             :: ask the running launcher to stop what it started
FindYourJob.cmd dev              :: development: backend + Vite dev server (hot reload)
FindYourJob.cmd dev --reload     :: ... and restart the backend on code changes
FindYourJob.cmd shortcut         :: add a Start menu shortcut (--where desktop or startup, --remove)
```

`python -m src.launcher ...` is the same thing from an activated virtual environment.

Exit codes: `0` success, `1` a component failed to start (the last lines of its log
are printed), `2` the installation is incomplete (each problem is listed with its fix).

## First-time setup

The launcher never installs anything. It tells you what is missing:

```bat
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e .
cd frontend && npm ci && npm run build
copy .env.example .env      :: optional; fill in only what you use
```

The first pipeline run downloads the sentence-embedding model (about 470 MB, once, from
the Hugging Face Hub).

## Logs

| File | Content |
|---|---|
| `logs\launcher\launcher.log` | what the launcher printed |
| `logs\launcher\backend.log`, `vite.log`, `frontend-build.log` | raw output of each child the launcher started (one previous generation kept past 5 MB) |
| `logs\backend\backend-<date>.log` | the backend's own application log (rotating) |

`logs/` is git-ignored. The launcher never prints or logs the content of `.env`.

## Not running at logon

The app starts when you sign in only if you add the startup shortcut (above). At each start, the tray app
removes this installation's "Start with Windows" entry (the per-user `Run` value
`FindYourJobWithAI` an earlier 2.x version could set; another copy's entry is left alone). At its
first start it also removes the per-user Task Scheduler task of 1.x, `FindYourJobWithAI_Backend`
(which started the backend alone, from `scripts\install_startup.py`, a script removed in 2.0).
It deletes that exact name only, logs the outcome in `logs\launcher\launcher.log`, and writes
`logs\launcher\.legacy-task-checked` once the task is removed or found absent; if the removal
failed, it tries again at the next start.

`schtasks /Delete /TN FindYourJobWithAI_Backend /F` is now only a fallback: for when the log says
the task could not be removed, or when the app is never started through the tray. Until the task
is gone, the launcher still detects and reuses the backend it starts. A task that `schtasks
/Query` cannot read (for example one created with other rights) is treated as absent and not
retried; the logged `/Query` output and this command cover that case. n8n support was removed in
2.0 too: remove its logon task, if you registered one, with
`schtasks /Delete /TN FindYourJobWithAI_N8n /F`.

## Installing, updating, uninstalling

There is no installer: the app runs from its folder (which may contain spaces).

- **Update:** stop the app, `git pull`, then `.venv\Scripts\python -m pip install -e .`
  if `pyproject.toml` changed and `cd frontend && npm ci` if `package-lock.json`
  changed. The launcher rebuilds the dashboard by itself. If only `git pull` was needed, you
  can leave the app running: closing its window does not quit it, so opening the app again
  finds the previous version still running and offers to restart it. **No** opens the running
  version. The question warns you when a search or a scan may be running, because a restart
  interrupts it.
- **Uninstall:** stop the app, remove the shortcut (`FindYourJob.cmd shortcut --remove`)
  and the 1.x startup task if it is still there (see above), then delete the folder. Back up `data/` and your
  `config/*.local.yaml` and `.env` first if you want to keep them. The embedding model
  cache lives in `%USERPROFILE%\.cache\huggingface`.

## Security notes

- The backend binds to `127.0.0.1` only, and refuses requests whose `Host` is not this
  machine (DNS rebinding) and cross-site writes from web pages
  (`src/api/origin_guard.py`). It has no login: every process of every account on this
  machine could call it, so by default it serves only processes of your Windows account
  (owner decision D5; `API_SAME_USER_ONLY=0` in `.env` turns that off). A refused request
  gets a 403 that says why, and the backend log names the reason.
- The stop request is a named event in your logon session; only your own processes can
  send it, and it can only stop the app.

## Troubleshooting

| Message | Meaning / fix |
|---|---|
| `[XX] packages ... missing` | run `.venv\Scripts\python -m pip install -e .` |
| `[XX] dashboard is not built` | install Node.js 22 LTS (or 20.19+), then `cd frontend && npm ci && npm run build` |
| `port 8100 is already used by another program` | only with a fixed port (`FYJ_PORT`, `--port`): stop that program, choose another port, or remove `FYJ_PORT` to let the launcher pick a free one |
| `port ... is used by another copy of Find Your Job With AI` | a backend this launcher did not start (another install, a terminal, the startup task) answers on the fixed port without this instance's token: the launcher never connects to it. Stop it, or remove `FYJ_PORT` |
| `backend exited during startup` | the printed log lines say why (often a broken `.env` value or a locked database); full output in `logs\launcher\backend.log` |
| `backend did not become ready within 180s` | startup on a large database can be slow: `--timeout 600` |
