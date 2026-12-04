# Issue #287 plan: count expiry misses only within the scope that was read completely

- Worktree: `/home/user/fyj-wt/fyj-287`, detached at `origin/main` 9f33b59 (no branch).
- Mode: plan. Nothing implemented, nothing committed.
- Size: **Big**. It touches 4 `src/` packages (`collectors`, `models`, `pipeline`, `storage`)
  plus docs. It changes 3 contracts: `CollectorResult`, the `Job` model, and the
  `job_provenance` schema. Estimate: ~200 changed non-test lines and ~420 test lines.

## Shared part

### Issues covered

Only #287 ("Expiry counts an offer missing after its query or board was removed").

### Owner answers used (2026-12-04, chat, quoted)

> "Fix, all 4 collectors (Recommended)": record which scope (board token / France Travail query
> work key; all keys when found by several) found each offer; collectors report which scopes were
> read completely; a miss is counted only when one of the offer's recorded scopes for that source
> was read completely this run. Offers from a removed board/query are simply carried (ADR 0035)
> and expire as stale after expire_after_days_unseen (30). Offers stored before the fix (no
> recorded scope) keep today's source-level counting until they are seen again and get a scope.

The orchestrator's requirements also apply:
- the migration is additive and idempotent;
- collectors that report no scopes keep the source-level behaviour;
- ADR 0035 is updated;
- every consumer is checked.

### How this plan reads the owner answer for partially read sources

The answer says "a miss is counted **only when** …". The plan treats this as a **narrowing** of
today's rule, not a widening. A source must still pass every source-level gate in
`sources_counting_misses` (`src/pipeline/orchestrator.py:1682-1696`):
- `listing_complete`;
- status `completed`;
- no request cap;
- no yield anomaly;
- at least one offer;
- not HelloWork.

Only then are the per-scope rules applied. A partially read source (one board failed, or one
France Travail query saturated or failed) counts **no** miss, exactly as today. Its collector
still reports per-scope completeness honestly, so a later change could count misses for the
complete scopes of a partial source. That change would be a behaviour change. It is out of scope
here (see Follow-ups).

Owner confirmation (2026-12-04, chat), asked: should fully read boards/queries count misses
even when the source as a whole was partial? Answer: "No, keep today's rule (Recommended)" — a
partly read source counts no miss at all, as now.

### Implementation order and commits

1. `feat(storage): record listing scopes in job provenance`
   - `src/storage/migrations.py`, `src/storage/sqlite.py`, `src/models/job.py`
   - `src/collectors/base.py`: only the shared symbols `LISTING_SCOPES_KEY`, `listing_scope()`
     and `CollectorResult.complete_scopes` (default `None`). Nothing sets or reads them yet.
   - tests: storage, migration (`tests/test_expiry_scopes.py` storage part,
     `tests/test_storage_migrations.py`)
   - this plan file
2. `fix(pipeline): count expiry misses only in completely read scopes`
   - `src/pipeline/normalize.py`, `src/pipeline/deduplicate.py`, `src/pipeline/orchestrator.py`
   - pipeline unit tests (normalize, the two dedup tests, `test_complete_scopes_by_source`)
3. `feat(collectors): report listing scopes and completely read scopes`
   - `greenhouse.py`, `lever.py`, `smartrecruiters.py`, `france_travail.py`
   - collector tests, the parametrized regression test (4 collectors), and the end-to-end test
   - these need both the collectors and the pipeline, so they land here
4. `docs(adr): expiry misses are counted per listing scope`
   - `docs/adr/0035-persistent-job-list.md`, `docs/reference.md`
   - the body carries `Closes #287`

Each commit is green on its own, and no commit changes stored payloads:
- Commit 1 adds a storage parameter that defaults to today's behaviour, plus unused symbols.
- Commit 2 reads a raw key and a result field that no collector sets yet. Every `Job` has
  `listing_scopes == {}`, every provenance row gets NULL scopes, and `complete_scopes_by_source`
  returns `{}`, so expiry is exactly today's.
- Commit 3 makes the collectors set them. Normalization already strips `_listing_scopes`, so
  it never reaches a stored `raw_payload`.

(An earlier draft proposed collectors before the pipeline, which would store `_listing_scopes`
in `raw_payload` for one commit, and then 1, 3, 2, which cannot build because the pipeline
imports `collectors/base.py` symbols. Both are replaced by the order above.)

### Files touched by more than one commit

None. Each file belongs to exactly one commit.

### Interactions with other open work

- **#338** (HelloWork staging skills) changes `src/hellowork/staging.py`, and possibly the
  prefetched-HelloWork block of `orchestrator.py` (~lines 618-636). This plan edits
  `orchestrator.py` only at:
  - the `_run_source` stats block (~569-571);
  - the expiry call (~1452-1460);
  - next to `sources_counting_misses` (~1682-1697).

  Each hunk is at least 45 lines away from #338's block, so git merges them without conflict.
  Do not reformat the file. Whichever lands second rebases with `git pull --rebase`.
- **#265** (carry-over rule for a preflight-skipped source) will edit `src/pipeline/carryover.py`
  and ADR 0035. This plan does not touch `carryover.py`. In ADR 0035 it edits only list item 1 of
  "An offer leaves the main list only because" and adds one bullet after it. If #265 lands first,
  re-apply the two ADR lines by hand. They are independent rules.
- HelloWork stays in `EXPIRY_EXCLUDED_SOURCES`, and its prefetched `Job`s carry no scopes.

---

## Issue #287

### Problem statement

Expiry counts a miss for every active, unseen offer that has a `job_provenance` row for a source
that read "its whole listing" this run. "Whole listing" means the boards or queries configured
**now**. Two cases go wrong:
- A Greenhouse board, Lever site or SmartRecruiters company/country is removed from the config.
- A France Travail query disappears because the profile changed.

In both cases the offers that scope found are no longer read, yet they each get a miss per run.
After `expire_after_missed_runs` (3) runs they expire with reason `not_seen`, although the
employer still lists them. They should instead be carried (ADR 0035) and age out as `stale`
after `expire_after_days_unseen` (30) days.

### Evidence (commands + output)

The real `GreenhouseCollector` was run with HTTP mocked, through the same steps as the pipeline:
1. `normalize_jobs`
2. `upsert_jobs_batch`
3. `record_provenance`
4. `apply_expiry(sources_counting_misses(...))`

The database is temporary. The script is
`/tmp/claude-0/s/750632309686/scratchpad/repro287.py` (not committed).

```
$ cd /home/user/fyj-wt/fyj-287 && python3 -c "import src;print(src.__file__)"
/home/user/fyj-wt/fyj-287/src/__init__.py
$ python3 /tmp/claude-0/s/750632309686/scratchpad/repro287.py
run 0 (alpha+beta): {'reactivated': 0, 'missed': 0, 'expired_valid_through': 0, 'expired_not_seen': 0, 'expired_stale': 0}
run 1 (alpha only): {'reactivated': 0, 'missed': 1, ...}
run 2 (alpha only): {'reactivated': 0, 'missed': 1, ...}
run 3 (alpha only): {'reactivated': 0, 'missed': 1, 'expired_valid_through': 0, 'expired_not_seen': 1, 'expired_stale': 0}
('Dev A', 'active', 0, None)
('Dev B', 'expired', 3, 'not_seen')
```

`Dev B` is still listed on board `beta`. It expired only because `beta` was removed from the
configuration. (`D:/fyjc/Scripts/python.exe` does not exist on this Linux host, so `python3` was
used, as the agent rules allow.)

`docs/reference.md:200-201` already records this as a known gap: "an offer found by a query or
board the user later removed is still counted missing by a complete source."

### Root cause

- `src/storage/sqlite.py:450-457` (`Storage.apply_expiry`) counts a miss when
  `id IN (SELECT job_id FROM job_provenance WHERE source IN (<complete sources>))`. That test is
  per **source**.
- `job_provenance` (`src/storage/migrations.py:202-214`) is keyed by `(job_id, source)`. It does
  not record which board or query found the offer.
- `sources_counting_misses` (`src/pipeline/orchestrator.py:1682-1696`) reads
  `by_source[name]["listing_complete"]`.
- The collectors set `listing_complete` for the whole source, meaning "every board or query
  configured **this run** was read":
  - `greenhouse.py:94`
  - `lever.py:98`
  - `smartrecruiters.py:98`
  - `france_travail.py:311-312`, where every work key must be `exhausted`

  A removed scope is not part of "this run", so its offers look missing from a complete listing.
- France Travail also deduplicates offers across queries (`france_travail.py:540-551`), so today
  even the collector forgets the second query that found an offer.

### Classification & severity

- Classification: **bug**, in data correctness: wrong expiry reason, and offers hidden too early.
- Severity: P3 / medium. The offer disappears from the main list (`status = expired`) after 3
  runs, although it is still open. The fix is reversible: a later sighting re-activates it.
- Complexity: medium-high. There are 3 contract changes, 4 collectors, and storage SQL.
- Regression risk: medium. The expiry rule is shared by all 4 complete-listing sources. The
  mitigations are:
  - source-level gates are unchanged;
  - offers without scopes keep today's rule;
  - every new path falls back to today's behaviour.

### Proposed solution

#### 1. Scope keys

A scope key is a string identifying one listing a collector reads. Keys are compared per source,
so the same key under two sources does not clash. They are built with one helper,
`listing_scope(text)` in `src/collectors/base.py`:

```python
" ".join(str(text).split()).lower()
```

It trims, collapses whitespace and lowercases. Keys are only compared, never sent to an API.

| Collector | Scope key(s) of the listing read | Keys recorded on an offer |
|---|---|---|
| Greenhouse | board token, e.g. `doctolib` | the token of the board that returned it |
| Lever | site slug, e.g. `mistral` | the slug of the site that returned it |
| SmartRecruiters, no `countries` filter | company identifier, e.g. `boschgroup` | `boschgroup` |
| SmartRecruiters, `countries` filter | `<company>?country=<cc>` per code, e.g. `boschgroup?country=fr` | `boschgroup?country=fr` **and** `boschgroup` (see 3) |
| France Travail, discovery query | the work key = the query, e.g. `infirmier` | every query that returned it |
| France Travail, département partition (#310) | work key `<query> [dép. <code>]`, e.g. `infirmier [dép. 63]` | the partition key **and** its parent query key (see 3) |
| France Travail, vocabulary partition | work key `<query> <term>`, e.g. `informatique développeur` | its own key only |

The work keys are exactly the keys of `per_query_status`, lowercased. The France Travail search
is fully defined by its work key: `_get_search_page` (`france_travail.py:720-726`) sends only
`motsCles`, plus `departement` for a partition. No other profile parameter changes the result
set behind a key.

#### 2. "Read completely" per scope

The collector reports a scope in `CollectorResult.complete_scopes` only when that scope's own
listing was read to its end. This is reported honestly even when other scopes of the run failed.

- **Greenhouse / Lever**: the board/site request returned without adding an error. A 404, an
  HTTP error, a JSON error or an unexpected format means the scope is not complete.
- **SmartRecruiters**: one `_collect_pages` pass (unfiltered, or one country) returned without
  adding an error. A pass interrupted by an exception (`collect()` catches it) is not complete,
  and neither are the passes after it.
- **France Travail**: `per_query_status[key]["stop_reason"] == "exhausted"`. These are not
  complete:
  - a saturated query (`api_offset_limit`);
  - a query that failed or came back partial (`error`);
  - a query skipped by the cap (`cap_reached`).

  A whole-collection failure (auth or HTTP) reports no complete scope.
- With `max_jobs` set, every collector reports `complete_scopes = []`. The cap can cut a listing
  in the middle while its status still says `exhausted`: France Travail truncates `new_unique`
  without changing `stop_reason`, see `france_travail.py:554-556`. Today `listing_complete` is
  already `False` whenever `max_jobs` is set, so nothing changes for capped sources.
- `listing_complete` keeps its current meaning and computation, unchanged.

The pipeline uses scope completeness only for a source that already passes
`sources_counting_misses`. See "How this plan reads the owner answer" above: a partially read
source counts no miss.

#### 3. Superset rule for filtered partitions

A France Travail département partition (`motsCles=q` + `departement=63`) returns a **subset** of
the unfiltered query `q`. The offer belongs to `q`'s listing even when it lies beyond `q`'s
3,000-offer window. So an offer found by `q [dép. 63]` also records `q`.

The same holds for SmartRecruiters: a `country=FR` pass is a subset of the unfiltered company
feed, so the offer also records `<company>`.

Effect: in a later run where `q` is no longer saturated, `q` is read completely. An absent offer
then counts a miss, as it does today, instead of staying carried for 30 days.

Vocabulary partitions (`q term`) get **no** superset key. FT keyword semantics are not verified
to make `q term` a subset of `q`.

#### 4. Which scopes are stored

`job_provenance.scopes` holds the keys from the offer's **latest sighting** for that source,
replaced on each sighting. They are not accumulated, for this reason:
1. An offer was found by `python` in run 1, and only by `data` in later runs.
2. Then `data` is removed.

An accumulated `python` scope, still read completely, would count misses for an offer that no
current scope lists. That is the bug again.

A sighting with no scopes (a collector that reports none) leaves the stored value unchanged:
`COALESCE(excluded.scopes, job_provenance.scopes)`.

#### 5. The miss rule (`apply_expiry`)

An active offer not seen this run gets a miss when it has at least one `job_provenance` row
`p` with `p.source` in the counting sources, and one of these holds:
- **(a)** `p.scopes` is NULL or not valid JSON. The offer was stored before the fix, or by a
  collector without scopes, so today's source-level rule applies.
- **(b)** the collector of `p.source` reported no scopes this run. This covers collectors without
  scope support, a test fake, or a downgrade. Source-level rule.
- **(c)** one of `p.scopes` is in this run's `complete_scopes` of `p.source`.

Offers whose recorded scopes were not read this run (a removed board or query) get no miss. They
are carried by the existing carry-over (ADR 0035, `carryover.py`) and expire as `stale` after
`expire_after_days_unseen`. That cap is unchanged: `apply_expiry` stale branch,
`sqlite.py:466-475`.

#### 6. Transport

- **Per offer**: the collector writes the reserved raw key `_listing_scopes` (list of keys,
  constant `LISTING_SCOPES_KEY` in `base.py`) into each raw dict.
- `normalize_job` moves it into the new in-memory field
  `Job.listing_scopes: dict[str, list[str]]` (source → keys) and keeps it **out** of
  `raw_payload`, so stored payloads are unchanged.
- Cross-source deduplication unions a merged duplicate's `listing_scopes` into the kept offer. It
  already merges `sources`.
- `record_provenance` writes `scopes` for each `(offer, source)` row.
- **Per run**: `CollectorResult.complete_scopes: list[str] | None = None`. `None` means "does not
  report scopes", which gives source-level behaviour.
- `_run_source` copies a reported list to `source_stats["complete_scopes"]`. It is persisted in
  the run's stats as a diagnostic. The API's `SourceStats` ignores unknown keys, as it does
  `listing_complete`.
- A new helper `complete_scopes_by_source(by_source, counting)` builds the mapping passed to
  `apply_expiry(..., complete_scopes=...)`.

#### Names line up

The same configured source name (the `name:` of the `sources.yaml` entry, e.g. `france-travail`,
not the collector's own `source_name` `france_travail`) is used in all three places:
- `normalize_jobs(name, ...)` (`orchestrator.py:557`), so `Job.source` and the
  `Job.listing_scopes` key;
- `job_provenance.source` (written from `Job.source` / `Job.sources`);
- the `stats.by_source` key (`orchestrator.py:610`), so the `complete_scopes` lookup.

#### France Travail today

A single saturated France Travail query already blocks every France Travail miss:
`listing_complete` requires every work key to be `exhausted` (`france_travail.py:311-312`).
This plan keeps that gate. So département partitions and the superset rule matter only in runs
where no query saturated, for offers that an earlier, saturated run tagged with a partition key
plus its parent.

#### Storage choice: `ensure_columns` on `job_provenance`, not a new table

There is exactly one scope set per `(job_id, source)`, replaced on each sighting. That maps onto
one nullable column updated in the existing `ON CONFLICT` upsert. A column also needs nothing
else:
- no new table to classify in `src/storage/data_classes.py`;
- no entry in `src/storage/cleanup.py` `DERIVED_TABLES`, because a row's scopes go with it;
- no extra join to delete or export.

`ALTER TABLE … ADD COLUMN scopes TEXT` is metadata-only in SQLite, so no rebuild and no backup.
It is idempotent through `ensure_columns`, which runs at every start. NULL means "unknown", which
is exactly the pre-fix state the owner wants, so there is **no backfill and no `DataMigration`**.

The query uses `json_each`, which is already used in `src/api/routes/jobs.py:769`. JSON1 is built
in since SQLite 3.38; this host has 3.53.1. `json_valid()` guards against malformed values.

A separate table `(job_id, source, scope)` would allow a plain join, but it costs:
- a new data-class entry;
- a cleanup entry;
- delete-then-insert on every sighting.

Rejected.

Privacy: France Travail keys are profile-derived search terms. The same strings are already
persisted in every run's `stats.by_source[...].per_query_status`. `job_provenance` is class
`public`, and the keys are not personal activity. No `PERSONAL_COLUMNS` change.

### Files/components affected

| File | Change | ~Lines |
|---|---|---|
| `src/storage/migrations.py` | `JOB_PROVENANCE_COLUMNS = {"scopes": "TEXT"}` + comment | 5 |
| `src/storage/sqlite.py` | `ensure_columns` for `job_provenance`; `record_provenance` writes scopes; `apply_expiry(complete_scopes=...)` | 45 |
| `src/models/job.py` | `listing_scopes: dict[str, list[str]] = {}` (in-memory, not a `jobs` column) | 5 |
| `src/collectors/base.py` | `LISTING_SCOPES_KEY`, `listing_scope()`, `CollectorResult.complete_scopes`, docstrings | 20 |
| `src/collectors/greenhouse.py` | per-board scope on raw dicts; `complete_scopes` | 12 |
| `src/collectors/lever.py` | same, per site | 12 |
| `src/collectors/smartrecruiters.py` | per-pass scope (+ superset key); `complete_scopes` | 22 |
| `src/collectors/france_travail.py` | `self._offer_scopes` filled in the merge loop (all queries, + parent for dép. partitions); attach in `collect`; `complete_scopes` from `per_query_status` | 30 |
| `src/pipeline/normalize.py` | read/strip `_listing_scopes` into `Job.listing_scopes` | 12 |
| `src/pipeline/deduplicate.py` | union `listing_scopes` on cross-source merge | 6 |
| `src/pipeline/orchestrator.py` | copy `complete_scopes` to `source_stats`; `complete_scopes_by_source`; pass to `apply_expiry` | 22 |
| `docs/adr/0035-persistent-job-list.md` | rule wording | 6 |
| `docs/reference.md` | expiry paragraph; remove the "Known gap" sentence | 8 |

The total is about 205 non-test lines across 13 files. Tests are in 7 files, about 420 lines. The
file count is above the ~10 in CLAUDE.md §11.8; this plan is the approval for it.

### Required changes

1. **`migrations.py`**: add `JOB_PROVENANCE_COLUMNS: dict[str, str] = {"scopes": "TEXT"}`. The
   comment says it holds the JSON array of the listing scopes of the latest sighting, and that
   NULL means unknown (pre-#287, or a collector without scopes). `JOB_PROVENANCE_DDL` stays
   unchanged, so new and old databases take the same `ensure_columns` path.
2. **`sqlite.py` `init_db`**, right after `conn.executescript(JOB_PROVENANCE_DDL)` (line 192):
   `ensure_columns(conn, "job_provenance", JOB_PROVENANCE_COLUMNS)`.
3. **`sqlite.py` `record_provenance`**:
   - Each row gets
     ```python
     keys = sorted(set(job.listing_scopes.get(source) or ()))
     scopes = json.dumps(keys) if keys else None
     ```
     A row never stores `'[]'`: no keys means NULL, which keeps the stored value through the
     `COALESCE` and, for a new row, gives the source-level fallback (a). (`json.dumps([])` is the
     truthy string `'[]'`, so `json.dumps(...) or None` would not work.)
   - The upsert adds `scopes` to the column list, plus
     `scopes = COALESCE(excluded.scopes, job_provenance.scopes)`.
   - The docstring is updated.
4. **`sqlite.py` `apply_expiry`**:
   - New keyword `complete_scopes: Mapping[str, Collection[str]] | None = None`.
   - With `None` or an empty mapping, the SQL is today's, byte for byte (the source-level rule).
   - Otherwise, fill two temp tables, cleared like `expiry_seen`:
     - `expiry_scope(source, scope)`, for sources in `complete_sources` only;
     - `expiry_scoped_source(source)`.
   - Then run a subquery correlated on the offer, so `json_each` only runs on the provenance
     rows of active, unseen offers (`idx_job_provenance_source` does not help here; the primary
     key `(job_id, source)` does):
     ```sql
     UPDATE jobs SET missed_runs = missed_runs + 1
      WHERE status = 'active' AND id NOT IN (SELECT id FROM expiry_seen)
        AND EXISTS (SELECT 1 FROM job_provenance p
                     WHERE p.job_id = jobs.id
                       AND p.source IN (<complete_sources>)
                       AND (p.scopes IS NULL OR NOT json_valid(p.scopes)
                            OR p.source NOT IN (SELECT source FROM expiry_scoped_source)
                            OR EXISTS (SELECT 1 FROM json_each(p.scopes) s
                                        JOIN expiry_scope e ON e.source = p.source AND e.scope = s.value)))
     ```
   - The docstring states the per-scope rule and the two fallbacks.
5. **`models/job.py`**: add
   `listing_scopes: dict[str, list[str]] = {}` after `sources`, with a comment that it is
   in-memory only (#287): the listing scopes per source that found the offer this run, persisted
   through `job_provenance.scopes`.
   - `upsert_job`, `upsert_jobs_batch` and `migrate.py` use explicit column lists, so nothing is
     added to `jobs`.
   - `Job.from_dict` defaults it.
   - `decisions/storage.snapshot_payload` whitelists fields, so its hash is unchanged.
6. **`collectors/base.py`**:
   - `LISTING_SCOPES_KEY = "_listing_scopes"`.
   - `def listing_scope(text: str) -> str`.
   - `CollectorResult.complete_scopes: list[str] | None = None`, with a comment: "scopes whose
     own listing was read to its end this run; None = this collector does not report scopes
     (expiry then counts per source)".
   - Extend the `listing_complete` comment to point to `complete_scopes`.
7. **`greenhouse.py` / `lever.py`**:
   - In `_collect_board` / `_collect_site`: `scope = listing_scope(token)`, and each mapped dict
     gets `mapped[LISTING_SCOPES_KEY] = [scope]`.
   - The method returns `True` when it added no error and did not stop on the cap.
   - `collect()` collects the completed scopes into `complete` and passes
     `complete_scopes=sorted(set(complete)) if self.max_jobs is None else []`. A board listed
     twice in the config therefore appears once.
   - With no board configured, the early return leaves `complete_scopes=None`. It is unchanged:
     it is an error case and counts nothing anyway.
8. **`smartrecruiters.py`**:
   - `_collect_pages` gets a `scopes: list[str]` argument, set on each appended dict.
   - It returns `True` when it reached the end with no new error.
   - `collect()`:
     - unfiltered pass: scope `[base]`, where `base = listing_scope(company_identifier)`;
     - country passes: scope `[f"{base}?country={code.lower()}", base]`.
   - On completion of a pass, its own key (the first) goes into `complete`.
   - `complete` is initialized before the `try`, so an exception keeps the passes already done.
   - `complete_scopes=sorted(set(complete)) if self.max_jobs is None else []`.
9. **`france_travail.py`**:
   - `self._offer_scopes: dict[str, list[str]] = {}` is reset at the start of
     `_search_all_queries`.
   - In the merge loop, for every raw item of a processed query (duplicates included, before the
     `seen_ids` check), append `listing_scope(query)` to `self._offer_scopes[id]` **if it is not
     already there**. When `query in self._work_params` (a département partition), also append
     `listing_scope(parent_query)`, again only if absent. The cap-skip branch records nothing.
   - In `collect()`, after `_normalize_fields(raw)`, set
     `out[LISTING_SCOPES_KEY] = self._offer_scopes.get(raw.get("id") or "")` when non-empty.
     This uses the normalized dict, not `raw`, so `_france_travail_raw` is unchanged.
   - `complete_scopes = sorted({listing_scope(k) for k, s in per_query_status.items() if s.get("stop_reason") == "exhausted"})`
     when `self.max_jobs is None`, else `[]`.
   - Initialize `complete_scopes: list[str] = []` before the `try`, so an auth/HTTP failure
     reports `[]`.
   - `_search_all_queries` keeps its return signature; tests call it.
10. **`pipeline/normalize.py` `normalize_job`**:
    - Read `scopes = raw_data.get(LISTING_SCOPES_KEY)`.
    - If it is a list with string items, set
      `job.listing_scopes = {source_name: sorted({listing_scope(s) for s in scopes if str(s).strip()})}`.
    - Set `job.raw_payload` to a copy of `raw_data` without the key, but only when the key is
      present; otherwise keep the same object as today.
11. **`pipeline/deduplicate.py` `cross_source_deduplicate`**: in the merge branch (line ~221),
    for each `src, keys` in `job.listing_scopes` **with `src != kept.source`**, union `keys` into
    the kept offer's list for `src`, keeping it sorted and unique.
    - Despite its name, tier 3 (company + title + location + employment type,
      `deduplicate.py:204-217`) can merge two offers of the **same** source, for example two
      Greenhouse boards `acme` and `acme-fr` posting the same vacancy under different ids. The
      duplicate is then another offer with its own id and stored row; lending its scopes to
      the kept offer would let a complete `acme-fr` count misses for the `acme` offer. So the
      kept offer's own source keeps only its own scopes.
    - Assign a new dict, so a shared default is never mutated.
    - Intra-source dedup is unchanged: its content-hash tier drops a *different* offer (another
      id), whose scopes must not be attributed to the kept one. The 4 collectors never return
      the same id twice: France Travail deduplicates internally, and a Greenhouse/Lever/SR
      posting belongs to one board.
12. **`orchestrator.py`**:
    - At ~569-570: `if isinstance(result.complete_scopes, list): source_stats["complete_scopes"] = sorted(set(result.complete_scopes))`.
      Only a list is copied; `None` (or anything else from a misbehaving collector) leaves no key,
      so that source counts per source.
    - New function after `sources_counting_misses`:
      ```python
      def complete_scopes_by_source(by_source, counting) -> dict[str, set[str]]:
          """The scopes each counting source read completely this run, for the sources whose
          collector reports scopes (#287). A source missing here counts per source."""
      ```
      It takes only names in `counting` whose row has a `list` under `complete_scopes`.
    - At the expiry call (~1454): compute `counting = sources_counting_misses(stats.by_source)`
      once, and pass `counting` plus
      `complete_scopes=complete_scopes_by_source(stats.by_source, counting)`.
    - `sources_counting_misses` itself is unchanged: same signature, same return, same tests.
    - Update the expiry comment above the call.
13. **Docs**:
    - ADR 0035, item 1: "missing from 3 complete listings in a row (`not_seen`, issue #86)"
      becomes "missing 3 runs in a row from a listing that was read completely and had found it
      (`not_seen`, issues #86, #287)".
    - New bullet: "Expiry counts a miss per listing scope (#287): a board, a site, a
      SmartRecruiters company or country, a France Travail query. An offer whose board or query
      was removed is carried and turns stale; offers recorded before #287 keep the per-source
      rule until they are seen again."
    - `docs/reference.md` (~186-201): describe scopes, `complete_scopes`, the superset rule, and
      the fallbacks. Remove the "Known gap" sentence.

### Tests to add or modify (names + what they assert, which fail before the fix)

New file `tests/test_expiry_scopes.py`. It uses temp DBs only and never reads the personal
profile; the end-to-end test uses `tests.fixtures.profiles.TEST_PROFILE_PATH`, like
`test_job_expiry.py`.

**Storage**

| Test | Asserts | Fails before? |
|---|---|---|
| `test_provenance_records_the_scopes_of_the_latest_sighting` | `record_provenance` writes `'["beta"]'`. A second sighting with `["alpha"]` replaces it. A sighting with no scopes keeps it. Empty list → NULL. | yes (no column / no field) |
| `test_a_miss_counts_only_when_a_recorded_scope_was_read_completely` | Two unseen offers of `greenhouse`, scopes `alpha` / `beta`, with `complete_scopes={"greenhouse": {"alpha"}}`. `alpha` → `missed_runs` 1, `beta` → 0. | yes (unknown kwarg) |
| `test_an_offer_found_by_several_scopes_counts_when_any_is_complete` | scopes `["a","b"]`, complete `{"b"}` → missed. | yes |
| `test_an_offer_recorded_before_the_fix_keeps_source_level_counting` | `scopes` NULL plus a scoped run → missed (owner rule). | yes (kwarg) |
| `test_a_source_without_reported_scopes_counts_per_source` | A row with scopes, `complete_scopes` lacking the source → missed. `complete_scopes=None` → same as today. | yes (kwarg) |
| `test_invalid_scopes_fall_back_to_source_level` | `scopes = 'not json'` → missed, no exception. | yes |
| `test_an_offer_of_a_removed_scope_is_carried_until_stale` | 3 scoped runs without `beta` → still active, 0 misses. With `stale_before` after its `last_seen_at` → `expired`/`stale`. | yes (expires `not_seen` today) |

**Migration** (in `tests/test_storage_migrations.py`)

| Test | Asserts | Fails before? |
|---|---|---|
| `test_an_old_job_provenance_gains_the_scopes_column` | Init a DB, `ALTER TABLE job_provenance DROP COLUMN scopes`, insert a row, re-init. The column exists, the row is intact with NULL scopes, and `db_migrations` has no new name. A third init does not fail and adds nothing. | yes |

`test_an_old_jobs_db_is_upgraded_as_before` stays unmodified and must pass.

**Collectors** (in the existing files)

`tests/test_greenhouse_lever_collectors.py`:

| Test | Asserts |
|---|---|
| `test_greenhouse_reports_board_scopes` | Each raw dict has `_listing_scopes == [token]`. `complete_scopes == ["alpha","beta"]`. A 404 board is absent from `complete_scopes`. With `max_jobs` → `[]`. |
| `test_lever_reports_site_scopes` | Same, per site. |

`tests/test_second_expansion_collectors.py`:

| Test | Asserts |
|---|---|
| `test_smartrecruiters_reports_company_and_country_scopes` | Unfiltered → `["acme"]`. With `countries: [France, Germany]`, offers have `["acme?country=fr","acme"]` and `complete_scopes == ["acme?country=de","acme?country=fr"]`. An `HTTPError` on the second country keeps the first. |

`tests/test_france_travail.py`:

| Test | Asserts |
|---|---|
| `test_an_offer_found_by_two_queries_records_both` | Shared id → `_listing_scopes == ["informatique","logiciel"]`, the offer appears once. Both keys are in `complete_scopes`. |
| `test_department_partition_offers_record_their_parent_query` | Reuses the #310 setup. Partition offers carry `["infirmier [dép. 63]","infirmier"]`. `complete_scopes` holds the two partition keys, not the saturated `infirmier`. |
| `test_failed_or_capped_queries_are_not_complete_scopes` | An error query is excluded. `max_jobs` set → `[]`. |

These collector tests fail before the fix: there is no `_listing_scopes` key and no attribute.
They compare scopes as sets or sorted lists, never by insertion order.
Existing assertions on `listing_complete` stay unmodified.

**Pipeline units**

| Test | Asserts |
|---|---|
| `tests/test_normalize.py::test_listing_scopes_move_to_the_job_not_the_payload` | `Job.listing_scopes == {"greenhouse": ["beta"]}`, `"_listing_scopes" not in job.raw_payload`. A raw dict without the key yields `{}` and the same payload as before. |
| `tests/test_deduplication.py::test_a_merged_duplicate_keeps_its_listing_scopes` | A LinkedIn keeper plus a Greenhouse duplicate (same URL) → the kept offer's `listing_scopes["greenhouse"] == ["beta"]`. |
| `tests/test_deduplication.py::test_a_same_source_tier3_merge_does_not_lend_its_scopes` | Calls `cross_source_deduplicate` directly, so intra-source dedup cannot remove the second offer first. Two Greenhouse offers: different ids and URLs, **different descriptions** (so different `content_hash`, and tier 2 does not match), same company/title/location/type (so tier 3 merges them). Scopes `acme` and `acme-fr`. One is kept and its `listing_scopes == {"greenhouse": ["acme"]}`. Fails before the fix with a naive union (`["acme", "acme-fr"]`). |
| `tests/test_expiry_scopes.py::test_complete_scopes_by_source` | Only counting sources, only list values. A source without the key is absent. |

**Regression: the issue's scenario for each collector**

`tests/test_expiry_scopes.py::test_an_offer_of_a_removed_scope_does_not_expire[greenhouse|lever|smartrecruiters|france_travail]`
is parametrized. It runs the real collector with HTTP mocked:
- Greenhouse/Lever: patch `_fetch_with_retry`.
- SmartRecruiters: `countries` FR→DE.
- France Travail: patch `httpx.Client.get/post`; queries `data`+`python` → `data`.

Fixtures follow the rule in "Fixture rule" below: every offer of a source has its own title and
description, so `deduplicate_jobs` keeps all of them.

Each case runs through `normalize_jobs` → `deduplicate_jobs` → `upsert_jobs_batch` →
`record_provenance` → `apply_expiry(counting, complete_scopes=complete_scopes_by_source(...))`.
That is the same sequence as the pipeline, as in the evidence script. The scenario is one run
with scopes A+B, then 3 runs with A only.

It asserts:
- B's offer stays `active` with `missed_runs == 0`;
- an offer A dropped gets 3 misses and expires `not_seen` (control: the rule still works).

Before the fix, B's offer is `expired`/`not_seen`.

**End-to-end**

`tests/test_expiry_scopes.py::test_removing_a_greenhouse_board_does_not_expire_its_offers`
runs `run_pipeline` 4 times with a `sources.yaml` source of `type: greenhouse`. The real
collector runs with `GreenhouseCollector._fetch_with_retry` monkeypatched, plus the
`FakeEmbeddings` pattern of `test_job_expiry.py:294-306`.
- Fixtures: every mocked Greenhouse offer follows the "Fixture rule" below, based on the shape
  that passes the test profile in `test_job_expiry.py:280-290` (company "Acme", location
  "Lyon"). Offer `n` (1-4) has title `Développeur Python <n>` and description
  `Python, FastAPI, SQL. CDI à Lyon. Poste <n>.`, plus its own id and URL. So each offer is
  stored and gets a provenance row. The source entry sets `rate_limit_delay: 0` in its
  `config:` block.
- Run 1 reads `[alpha, beta]` (alpha has 3 offers, beta 1, so removing beta is no yield
  anomaly: 3/4 > 0.2). After run 1 the test asserts that beta's `job_provenance` row has
  `scopes == '["beta"]'`. This proves the tagging reached storage before the removal.
- Runs 2-4 read `[alpha]`.

It asserts:
- beta's offer is `active` with 0 misses after run 4;
- `by_source["greenhouse"]["complete_scopes"] == ["alpha"]`.

It fails before the fix: the offer expires `not_seen`.

**Fixture rule (end-to-end and the parametrized regression test)**

Deduplication would otherwise remove offers before storage, for reasons unrelated to scopes:
- intra-source dedup drops a later offer of the same source whose `content_hash` matches.
  That hash is the MD5 of title + description (`deduplicate.py:145-155`,
  `normalize.py:239, 437-439`);
- cross-source tier 3 merges offers with the same company + title + location + employment type
  (`deduplicate.py:204-217`).

So within one source, no two mocked offers share title + description, nor company + title +
location + type. Offer `n` gets title `Développeur Python <n>` and description
`Python, FastAPI, SQL. CDI à Lyon. Poste <n>.` (still matching the test profile). The same
holds for each collector's case of `test_an_offer_of_a_removed_scope_does_not_expire[*]`:
- Lever: `text`/`descriptionPlain`;
- SmartRecruiters: `name` and the job-ad text;
- France Travail: `intitule`/`description`.

Each test first asserts that every mocked offer was stored (row count), so a dedup surprise
fails loudly instead of passing for the wrong reason.

**Unmodified, must stay green**

- `tests/test_job_expiry.py`, including `sources_counting_misses` parametrization and the
  fake-board pipeline test (source-level fallback)
- `tests/test_job_provenance.py`
- `tests/test_run_outcome.py`
- `tests/test_failed_run_consistency.py`
- `tests/test_job_list_persistence.py`
- `tests/test_data_cleanup.py`
- `tests/test_data_classification.py`
- `tests/test_evaluation_coverage.py`
- `tests/test_france_travail_web_collector.py`

**Commands**

- `python -m pytest tests/test_expiry_scopes.py tests/test_job_expiry.py tests/test_job_provenance.py tests/test_storage_migrations.py tests/test_greenhouse_lever_collectors.py tests/test_second_expansion_collectors.py tests/test_france_travail.py tests/test_normalize.py tests/test_deduplication.py -q`
- then `python scripts/compare_failures.py --run`. This is shared code, so `OK: …` is required.
- `ruff check` / `mypy` on touched lines: advisory.

### Migration / compatibility

- **Database**: one nullable column, added by `ensure_columns` at every start. It is idempotent,
  metadata-only, needs no backup or data migration, and no `db_migrations` entry.
- An older build opening an upgraded database ignores the extra column. Its `INSERT … ON
  CONFLICT` names explicit columns, so the column stays as it was.
- Existing rows have NULL scopes, so they keep the per-source rule (owner) until their offer is
  seen again.
- Known consequence, accepted by the owner: a pre-fix offer from a board/query that is **already**
  removed is never seen again. It keeps NULL scopes and can still expire `not_seen`.
- **`CollectorResult.complete_scopes`**: optional, defaults to `None`. Other collectors, the
  collector canary, tests and fakes are unchanged and keep source-level counting.
- **`Job.listing_scopes`**: optional, defaults to `{}`. It is not stored in `jobs`, so carried
  offers (`Job.from_dict`) and HelloWork staging have none. It is not in API schemas (they build
  their own models).
- **`raw_payload`**: unchanged. The reserved key is stripped in normalization.
- **Run stats**: `by_source[...]["complete_scopes"]` is new and diagnostic. The API's
  `SourceStats(**v)` ignores it (no `extra="forbid"`), and `ops/monitor.py` reads named keys
  only.
- **`apply_expiry`**: the new keyword defaults to today's behaviour. Its only caller is the
  orchestrator. Tests call it positionally, which still works.

### Regression risks

1. **Fewer misses than intended**, so closed offers linger until stale (30 d) instead of 3 runs.
   This happens if a collector forgets to tag an offer or report a scope. Mitigations:
   - fallback (a): an untagged offer → NULL → per source;
   - per-collector tests on both outputs;
   - the regression control asserts that a dropped offer of a read scope still expires.
2. **More misses than intended.** This is impossible by construction: rule (c) is a subset of
   today's rule, and (a)/(b) equal today's. Source-level gates are unchanged.
3. **Scope key drift**: a case or whitespace change in config or profile gives a new key. Old
   offers are then carried until seen under the new key, or stale. `listing_scope()` reduces
   this. Seen offers re-tag immediately.
4. **France Travail superset rule**: only département partitions add the parent key. It is
   correct because `departement` only filters `motsCles` (`france_travail.py:488, 724`).
5. **SQLite JSON1 availability**: it is already required by `/api/jobs` stats
   (`json_each(jobs.skills)`), and invalid JSON is guarded. A failure inside `apply_expiry` is
   already caught and logged (`orchestrator.py:1461-1462`); it never fails the run.
6. **Performance**: the miss subquery is correlated on `p.job_id = jobs.id` (Required change
   4). For each active offer not seen this run, SQLite looks up its provenance rows through the
   primary key `(job_id, source)`, and runs `json_each` only on those rows of counting sources
   that have scopes. Cost grows with the number of active unseen offers, not with the whole
   provenance table. The `stage_times["expiry"]` timing will show it; a test database with a few
   thousand rows is enough to check it stays in milliseconds.
7. **Merge conflicts** with #338 / #265: see the Shared part.
8. Windows: write all files with LF (`git ls-files --eol` → `i/lf`).

### Acceptance criteria

- [ ] The issue scenario is reproduced by a test on current `main`. It fails before the fix for
      each of the 4 collectors, and in one end-to-end `run_pipeline` with Greenhouse.
- [ ] After the fix, an offer whose board, site, company/country or France Travail query was
      removed gets no miss, stays active (carried), and expires `stale` after
      `expire_after_days_unseen`.
- [ ] An offer missing from a scope that was read completely still gets a miss and expires
      `not_seen` after 3 runs.
- [ ] An offer found by several scopes counts a miss when any of them was read completely.
- [ ] Offers without recorded scopes (pre-fix), and sources whose collector reports no scopes,
      keep today's source-level counting.
- [ ] The migration is additive and idempotent, and an old-schema DB upgrades with data
      preserved.
- [ ] Partially read, capped or anomalous sources still count no miss (unchanged).
- [ ] ADR 0035 and `docs/reference.md` describe the rule. The "Known gap" sentence is gone.
- [ ] Targeted tests pass, and `scripts/compare_failures.py --run` reports `OK`.

### Out of scope / follow-ups

- **Counting misses for the complete scopes of a partially read source.** Examples: France
  Travail with one saturated query, or Greenhouse with one 404 board. Today these sources count
  nothing. Per-scope data now makes it possible, but it would raise expiry volume, notably for
  France Travail. Propose it as a separate issue; it needs an owner decision.
- **Superset rule for France Travail vocabulary partitions** (`q term` ⊂ `q`?). It needs a
  verified check of FT `motsCles` semantics.
- **Re-tagging pre-fix offers from scopes that are already removed.** The owner accepted that
  they keep the per-source rule. A one-shot backfill could infer Greenhouse/Lever scopes from
  `raw_payload` or the URL; that is not requested.
- **Showing `complete_scopes` in the Sources UI.** It is diagnostics only for now.
- **Other complete-listing collectors.** None other sets `listing_complete=True` today;
  France Travail web, Indeed and the feeds never count misses.

## Red Team verdict — round 1 (plan)

- Verdict: REQUEST_CHANGES · PLAN_SHA256 d026c3e2f647360d36d57e6b2b57a6741860e57dbe46a13c4f41c151a03964c9 · base 9f33b59
- F1 · bug · medium — `json.dumps([])` is truthy: `record_provenance` writes `'[]'`, never NULL; breaks COALESCE keep-rule and the fallback; untagged offer never misses. Store NULL when no keys.
- F2 · required-change · medium — commit order 1,3,2,4 cannot be green (pipeline needs collectors/base.py symbols); reorder: storage+model+base.py, pipeline, collectors, docs.
- F3 · bug · medium — cross-source dedup tier 3 can merge two same-source offers; union scopes only for `src != kept.source`; add test.
- F4 · completion · low — collectors return `sorted(set(...))` complete scopes; FT appends offer scope only if absent; tests compare as sets/sorted.
- F5 · completion · low — end-to-end fixtures must pass the test profile (reuse test_job_expiry shape), `rate_limit_delay: 0`, assert beta's row has `scopes == '["beta"]'` after run 1.
- F6 · completion · low — miss subquery is uncorrelated; correct the risk sentence, optionally correlate on `p.job_id = jobs.id`.
- F7 · completion · low — `_run_source` copies scopes only when `isinstance(result.complete_scopes, list)`.

## Dispositions — round 1

F1: accepted — fixed in Required changes 3 (`keys = sorted(set(...))`; `scopes = json.dumps(keys) if keys else None`; a row never stores `'[]'`).
F2: accepted — fixed in Shared part › Implementation order and commits (new order: storage + model + `collectors/base.py` symbols; pipeline; collectors + regression + end-to-end; docs; per-commit green reasoning).
F3: accepted — fixed in Required changes 11 (union only for `src != kept.source`, tier 3 same-source reason) and Tests › Pipeline units (`test_a_same_source_tier3_merge_does_not_lend_its_scopes`).
F4: accepted — fixed in Required changes 7, 8, 9 (`sorted(set(...))`, FT appends a key only if absent) and Tests › Collectors (compared as sets or sorted lists).
F5: accepted — fixed in Tests › End-to-end (test_job_expiry offer shape, `rate_limit_delay: 0`, `scopes == '["beta"]'` asserted after run 1).
F6: accepted — fixed in Required changes 4 (subquery correlated on `p.job_id = jobs.id`) and Regression risks 6 (corrected cost sentence).
F7: accepted — fixed in Required changes 12 (`isinstance(result.complete_scopes, list)`).

## Red Team verdict — round 2 (plan)

- Verdict: REQUEST_CHANGES · PLAN_SHA256 7d6408eec902581b8d47d83b90e19809b2d16b5c41087ee0f86e3f80778acce2 · F1–F4, F6, F7 resolved; F5 partly (see F8)
- F8 · bug · medium — end-to-end/regression fixtures share title+description within a source; intra_source_deduplicate collapses identical content_hash, so beta's offer is never stored. Distinct title+description per offer; no shared company+title+location+type within a source.
- F9 · completion · low — same-source tier-3 test: offers need different descriptions and the test must call cross_source_deduplicate directly, so it fails before the fix.

## Dispositions — round 2

F8: accepted — fixed in Tests › Fixture rule (new), Tests › End-to-end (titles `Développeur Python <n>`, descriptions `… Poste <n>.`), and Tests › Regression (points to the rule; each test asserts every mocked offer is stored).
F9: accepted — fixed in Tests › Pipeline units (`test_a_same_source_tier3_merge_does_not_lend_its_scopes` calls `cross_source_deduplicate` directly, the two offers have different descriptions, and it fails before the fix with a naive union).

## Red Team verdict — round 3 (plan)

- Verdict: APPROVE · PLAN_SHA256 7825745686c9015bc598864ffb8c472533639bf5d8e263ce5bda80034d0ba3e2 (approved hash; this section is bookkeeping appended after approval) · F8, F9 resolved
- F10 · completion · low — #338 landed on main (b0b8e82): start from origin/main; normalize step 10 edits `job.raw_payload = raw_data` (now ~line 264), away from #338's hunks; orchestrator hunks unchanged. Handled in the implementation brief.
