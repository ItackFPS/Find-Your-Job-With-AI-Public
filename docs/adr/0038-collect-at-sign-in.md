# 0038 — HelloWork is collected at Windows sign-in, searches stay manual

Status: accepted (owner decision of 2026-12-23 on issue #365). Amends
[0037](0037-every-source-on-manual-searches-simpler-privacy.md) (Q9, Q12).

## Context
A HelloWork scan takes about 30 minutes (one request per offer). Started after the user's search
(ADR 0037, Q12), its offers arrived half an hour after the click. A remote server was considered: it
costs money or a second machine, and the collection already works on the PC.

## Decision
- **Opt-in entry.** `FindYourJob.cmd shortcut --where startup` creates a shortcut in the user's Startup
  folder. It starts the tray app with no window and `--collect`. Without it, the app still never starts
  with Windows.
- **Collection only.** The tray asks `POST /api/scheduler/collect` at start, then every 30 minutes (the PC
  may wake from sleep on a new day). The scan has the trigger `daily`; no search follows it. Its offers wait
  in `hellowork_staging` for the user's next search.
- **One scan a day.** A scan is the day's scan when it completed today (local day), with the current
  configuration, more offers than errors, and nothing left to resume. The scan that follows a search is
  then skipped. A scan that brought nothing is tried again, at most 3 times a day.
- **A search comes first.** A user's search pauses a running scan at its next checkpoint; the scan chained
  after the search continues it. A pause holds for the day: the next day's scan continues it.
- **One process.** The app itself collects, not a second program: `jobs.db` keeps one owner, and opening the
  app shows the running instance.

## Consequences
- Offers collected so far are in the first search; the app opened right after sign-in has only those.
- Nothing is collected while the PC is off or asleep.
- The backend stays in memory during the session; **Quit** in the tray menu stops it until the next sign-in.
- The scanner reads the profile when the app starts: a profile changed during the session is scanned
  after the next start.
- Code: `src/scheduler/service.py` (`start_daily_scans`), `src/hellowork/scanner.py` (`done_today`),
  `src/launcher/tray.py` (`_collect_daily`), `src/launcher/run.py` (`cmd_shortcut`).
