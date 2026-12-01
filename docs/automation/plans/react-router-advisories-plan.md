# react-router advisories (issue pending owner approval) — plan

Status: plan written by the orchestrator 2026-12-01; tracking issue not yet created (creating
issues needs the owner's OK). Rename to `issue-<n>-plan.md` once the issue exists.

## Problem statement

The required `frontend` CI check fails on every pull request since 2026-12-01: its step
`npm audit --omit=dev --audit-level=high` reports react-router advisories.

## Evidence

- PR #334, run 46698518865, job `frontend`, step "Audit runtime dependencies": `react-router
  7.0.0 - 7.18.4 Severity: high … 2 vulnerabilities (1 moderate, 1 high)`.
- `gh api advisories/<id>` (published 2026-12-01):
  - GHSA-2rq8-3rm6-2w8f (high): react-router >= 7.0.0, < 7.18.5 → 7.18.5
  - GHSA-qhgm-jj2j-75wj (high): react-router >= 7.0.0, < 7.18.5 → 7.18.5
  - GHSA-mjj8-rxh9-q8f5 (medium): react-router >= 7.11.0, < 7.18.4 → 7.18.4
- `frontend/package.json:23` `"react-router-dom": "^7.18.2"`; lockfile resolves react-router and
  react-router-dom 7.18.2. Reproduced locally on `origin/main` 5c219b2: `npm ci` then
  `npm audit --omit=dev --audit-level=high` → "2 vulnerabilities (1 moderate, 1 high)".

## Root cause

The lockfile pins a react-router version inside the newly published vulnerable ranges. Nothing
in this repository changed; the advisory database did.

## Classification & severity

Security (dependency). The advisories target SSR/document rendering, data-loader
deserialisation and meta-refresh HTML; this app is a client-only Vite SPA, so exploitability
here is likely low (reasoning, not verified per advisory). Severity for the project is
**critical in effect**: a required check is red on every PR, so nothing can merge.

## Proposed solution

`npm install react-router-dom@^7.18.5 --ignore-scripts` in `frontend/`. npm resolves the newest
matching patch, 7.18.7 (published 2026-11-24), and rewrites the range to `^7.18.7`.

Alternative considered: pin exactly 7.18.5 (oldest patched release, 2026-10-27). Rejected by
default because 7.18.6/7.18.7 are patch releases of the same line and `^` would float to them on
the next install anyway; the Red Team may overrule.

## Files / components affected

- `frontend/package.json` (range of `react-router-dom`)
- `frontend/package-lock.json`: react-router 7.18.2 → 7.18.7, react-router-dom 7.18.2 → 7.18.7,
  set-cookie-parser 2.7.2 → 2.7.3 (transitive of react-router). No other version changes;
  `@types/react` and `csstype` flip `dev` → `devOptional` because react-router 7.18.7 declares
  an optional `@types/react` peer (types only; no install path here uses `--omit`).

## Tests

No new test: behaviour must not change. Gate = the CI job's own steps locally:
`npm run lint`, `npx tsc -b`, `npx vite build`, `npm test`, `npm run i18n:check`,
`npm audit --omit=dev --audit-level=high`.

## Migration / compatibility

None (patch release; no API change expected within 7.18.x).

## Regression risks

Routing behaviour changes in a patch release (low). Covered by the Vitest suite's routing tests
and the build.

## Acceptance criteria

- react-router and react-router-dom resolve to a patched 7.18.x; audit passes.
- All frontend CI steps pass locally and in CI.
- Lockfile version changes limited to the three packages above; plus two dev → devOptional
  flag flips from the new optional peer (Red Team round 1 correction).

## Owner decisions needed

Creating the tracking issue (the agent's attempt was refused by the permission check).

## Out of scope

react-router 8.

## Red Team verdict — round 1 (plan)

VERDICT: APPROVE · MODE: plan · REVIEWED_SHA: 5c219b2 (2026-12-01)

Summary of the evidence it recorded (full report kept in the session log):

- Independent restatement: the required `frontend` check fails on every PR because the lockfile
  pins react-router 7.18.2 inside three advisories published 2026-12-01; fix = move to a patched
  7.18.x (>= 7.18.5) without weakening the audit gate.
- Exploitability: the app uses declarative `BrowserRouter` only (`frontend/src/main.tsx:3`,
  `frontend/src/App.tsx:36-48`); the advisories affect Framework/SSR/RSC modes → not exploitable
  here (verified by code, stronger than the plan's "likely low"). Upgrade still required: the
  gate is version-based.
- Registry: 7.18.7 is `latest`, not deprecated, provenance attested, lockfile integrity matches.
  Changelog 7.18.3–7.18.7: declarative-mode changes are URL-validation hardening and a 12-marker
  cap on optional segments; the app has none.
- Gates run with the change: audit 0 vulnerabilities; lint exit 0 (pre-existing warnings);
  `tsc -b` exit 0; build OK; i18n:check passed; Vitest 62 files / 414 tests passed (full `<App/>`
  rendered by axe and pseudo-locale tests).
- Rejected alternatives: `overrides` or `--audit-level=critical` would hide the problem; exact
  7.18.5 pin acceptable but not required.
- Required changes: none blocking. Correction applied above (dev → devOptional flips).
- Residual risks: CI not yet run; lockfile written by npm 12 (lockfileVersion 3, read by npm 7+);
  7.18.7 is 7 days old (no cooldown policy in the repo); no manual browser smoke test.
