# 0036 — Job sources: France Travail first, unofficial sources opt-in, EURES, LinkedIn and Jooble out

Status: accepted (owner decisions of 2026-11-23 and 2026-11-24 on issue #259, recorded 2026-11-30).
Amended by [0037](0037-every-source-on-manual-searches-simpler-privacy.md) (2026-12-06): Indeed and HelloWork
are on whenever `config/sources.yaml` provides them; the opt-in and Settings › Sources are gone.
Reuses the findings of draft ADR 0031 (PR #194, never merged; numbers 0030 and 0031 stay unused).

## Context
No recorded decision said which sources the application may rely on. The findings gathered for #194
still hold: LinkedIn's User Agreement (§8.2) and HelloWork's CGU (art. 9.2) forbid scraping; Indeed is read
through the python-jobspy library, which Indeed does not offer; the France Travail API is closed to new
users; France Travail's website exposes about 200-character extracts, the full text sitting behind `t:ac=`,
which robots.txt disallows (#273).

On 2026-11-23 the owner set the frame: the application is for the owner's personal use, and the
repository stays open source. A zero-setup public release is no longer the target.

## Decision
Per source:

| Source | Decision | Default in the public repository |
|---|---|---|
| France Travail API | kept: the owner's own credentials; it must not fail | `active: true`; skipped with the reason when no credentials are set (fresh install), a failed login skips it for the run and marks the run partial (#303, #321) |
| France Travail website | kept: the only official French source without API credentials | `active: true`; validated 2026-11-30 (#323) |
| Indeed (python-jobspy) | kept, opt-in; terms-of-use risk accepted by the owner at validation | `active: true` but off until the user turns it on in Settings › Sources (its switch states the risk) |
| HelloWork | kept: the scheduled scan of public pages | staged scanner, off until the user turns it on |
| EURES | removed, no backup | removed (#318) |
| LinkedIn | removed; not to come back without the owner's agreement, and never by working around its protections | removed (#318); stored offers stay in the database |
| Jooble | not added | — |

Rules that follow:

- Keys and tokens stay in the local `.env` and are never committed.
- Keyed or unofficial channels ship off by default in the public repository; the user turns each one on,
  with its risk stated.
- Every source still passes its own validation and is turned back on by the user (ADR 0032); this ADR
  says which sources may be validated, not that any is on.
- The research on what a keyless public release could ship is kept for reference (#194, ADR 0031 draft).

## Consequences
- A fresh install without France Travail credentials collects from the France Travail website, plus
  Indeed and HelloWork if the user turns them on.
- `config/sources.yaml`, Settings › Sources and the documentation (`README.md`, `docs/reference.md`,
  `docs/collector-validation.md`) match this table; a change to any row is a new owner decision and a new
  ADR (or an amendment of this one).
- Bundesagentur and Arbetsförmedlingen stay inactive and frozen; they are not part of this decision.
