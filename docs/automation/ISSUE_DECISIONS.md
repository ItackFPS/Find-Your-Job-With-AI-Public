# Issue decisions

Questions only the owner can answer, each with the agent's recommendation. **Owner: edit any
"Owner answer" field directly** (in a PR, on GitHub's web editor, or tell the agent in chat and
it will quote you here).

Rules (owner condition C5):

- **Recommended answer** is written by the agent. It is never a decision.
- **Owner answer** is written only by the owner, or by the agent quoting the owner's own words
  with date and source. The agent never copies a recommendation into it.
- **Status**: `Awaiting confirmation` until the Owner answer is filled; then `Confirmed`. If the
  owner changes an answer later: `Changed`, with the old answer kept under "History".
- Issues that depend on an `Awaiting confirmation` question stay `Awaiting user decision` and
  are not implemented on the strength of the recommendation.
- Before asking a new question the agent searches this file and the issue thread; a confirmed
  answer is reused, never asked again.

Template:

```
## Issue #<n> — Question <k>: <short title>

**Context:** what decision is required and why it matters.
**Question:** the exact question.
**Recommended answer:** the agent's evidence-based recommendation.
**Reasoning:** why this beats the alternatives (evidence: file:line, measurements, links).
**Alternatives:** other reasonable options and their trade-offs.
**Status:** Awaiting confirmation | Confirmed | Changed
**Owner answer:** _(owner fills in)_
**Source of owner answer:** _(date + where: chat / issue comment / PR)_
**History:** _(previous answers, if changed)_
**Last updated:** YYYY-MM-DD
```

---

# Confirmed decisions imported from before this registry

These answers were given before 2026-12-01 and are recorded in the PRs and issues named. They
are paraphrases of the owner's answers, not verbatim quotes; the owner may correct any of them.

## Issue #320 — Question 1: API shape and UI placement for reactivation

**Context:** Reactivating a validated collector needs the Sources overview to expose the
collector type, and a place in the UI.
**Question:** Additive `type` field on `GET /api/sources/overview`, and where the control lives?
**Recommended answer:** additive `type` field; a reactivate button per row in Settings › Sources.
**Status:** Confirmed
**Owner answer:** Additive `type` field approved; reactivate button per Settings › Sources row.
**Source of owner answer:** owner in session 2026-11-30; recorded in PR #327 body ("The owner approved this API change").
**Last updated:** 2026-12-01

## Issue #322 — Question 1: HelloWork per-run detail-page budget

**Context:** Reading whole HelloWork listing pages for profiles with few métier slugs costs one
request per offer.
**Question:** What per-run budget of offer detail pages?
**Status:** Confirmed
**Owner answer:** 150 detail pages per run.
**Source of owner answer:** owner in session 2026-11-30; PR #329 body ("the owner chose 150").
**Last updated:** 2026-12-01

## Issue #322 / #323 — Question 2: supervised live runs

**Context:** Validating HelloWork and France Travail web needs real requests to those sites.
**Question:** May the agent run supervised live collector runs?
**Status:** Confirmed
**Owner answer:** Yes — supervised live runs with fixture profiles and a temporary database.
**Source of owner answer:** owner in session 2026-11-30; PR #330 body ("owner-authorised 2026-11-30").
**Last updated:** 2026-12-01

## Issue #323 — Question 3: who approves adding `france_travail_web` to `VALIDATED_COLLECTORS`

**Context:** PR #330 adds France Travail web to the validated list.
**Status:** Confirmed
**Owner answer:** Merging PR #330 is the owner's approval of the validation.
**Source of owner answer:** PR #330 body (2026-11-30). Under this registry: an automated merge of
#330 would be the agent approving it, so **#330 is not auto-merged**; it waits for the owner to
merge it or to confirm below.
**Last updated:** 2026-12-01

## Issue #260 — Question 1: decision-journal retention

**Context:** The decision journal grows without a bound that matches the database budget.
**Question:** Retention for journal records, and what happens to old rows?
**Status:** Confirmed
**Owner answer:** `record_retention_days` = 90; back up, then purge (one-time `jobs.db` copy per
bound, marker in `db_migrations`).
**Source of owner answer:** owner in session 2026-11-30; PR #332 body ("the owner chose it").
**Last updated:** 2026-12-01

## Issue #259 — Question 1: which job sources ship

**Status:** Confirmed
**Owner answer:** France Travail API and web kept; Indeed and HelloWork opt-in; EURES and
LinkedIn removed; Jooble not added; keyed or unofficial channels off by default.
**Source of owner answer:** owner comments on issue #259 (2026-11-23, 2026-11-24); PR #331.
**Last updated:** 2026-12-01

---

# Open questions

## Issue #323 — Question 4: may the automation merge PR #330?

**Context:** PR #330's body says merging it is the owner's approval of the France Travail web
validation. If the agent merges it, the agent, not the owner, has approved a product decision.
**Question:** Should PR #330 be merged by the automation once its review and CI pass, or only by
you?
**Recommended answer:** Only by you (or by the agent after you write "yes, merge #330" here).
**Reasoning:** Validating a collector changes which sources users get offered (a product
decision). The owner's earlier statement ties the approval to the act of merging.
**Alternatives:** Allow the automation to merge it after a passing review: faster, but it turns
a recommendation into an approval.
**Status:** Awaiting confirmation
**Owner answer:** _(owner fills in)_
**Source of owner answer:**
**Last updated:** 2026-12-01

## Issue #260 — Question 2: should fresh installs also make the one-time backup copy?

**Context:** PR #332 copies `jobs.db` once before the first purge at the 90-day bound ("back up,
then purge", your 2026-11-30 decision). As written, every install makes that copy at day 91,
including fresh installs that never ran under the old 365-day default. The copy is a full-size
file (~4.5 GB at steady state) that is never rotated away. The Red Team raised this on
2026-12-01 (PR #332 review round 1).
**Question:** Make the copy only for databases that hold rows written under the old, longer
retention, or for every install?
**Recommended answer:** Only when needed: the first time the 90-day bound applies, if the
database has nothing older than 90 days, record the marker without copying.
**Reasoning:** The backup's purpose was to protect rows kept under the 365-day promise. A fresh
install has none, so a permanent multi-GB copy there costs disk for nothing. Existing installs
with old rows still get their copy.
**Alternatives:** Copy for every install (current PR behaviour): simplest, but doubles the disk
footprint for everyone. No copy at all: contradicts your earlier decision.
**Status:** Awaiting confirmation
**Owner answer:** _(owner fills in)_
**Source of owner answer:**
**Last updated:** 2026-12-01
