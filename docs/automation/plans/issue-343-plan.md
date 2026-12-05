# Plan — issue #343: Profil page, France only, single highest-diploma field, remove unused sections

Size: **Big**. This is a contract change: the profile model forces values, `PUT /api/profile`
keeps only one education entry, and the onboarding draft changes. It is about 550–650 changed
non-test lines, mostly frontend deletions. Packages touched: `src/models`, `src/api`, `config/`,
`frontend/`.

## Shared part

- Issue covered: #343 only.
- Worktree: `D:/Documents/Perso/Moi/Projets/Programmation/Claude/FYJ-workspace/public-repo-worktrees/fyj-343`,
  detached at `origin/main` fe8b8b6.
- Related issues, not in scope:
  - **#342 C3** (recognising "De formation bac+5"): it reads the same education check, through
    `src/requirements/education.py::candidate_education`. This plan leaves that function and the
    gate untouched. #343 only provides the field. The two issues edit no common file, so they can
    land in either order.
  - **#342 C1** (level-fit ranking) may later read the same diploma field. Nothing is added for it
    here.
  - **#341** (French-only profile languages, 01b185f) is the pattern this plan reuses: the field
    is kept and a validator forces its value (`src/models/profile.py:353-357`).
  - **#276** (v1 fields still drive the filter) is the later cleanup of the fields this plan keeps
    but hides.
- Owner decisions, quoted:
  - 2026-12-04: "Profil deletions: Priorités de lieu (keep domicile + distance max), Modes de
    travail (all on), Parcours pro, Formation"; "French only everywhere ... télétravail France only,
    no Europe".
  - 2026-12-05: "Formation → ONE 'diplôme le plus élevé' select field (feeds bac+5 check)".
  - 2026-12-05 (chat), answers to the investigation questions:
    - **Q1 old fields: "Keep and force (Recommended)"**. Every field stays in the model and the
      API; validators force the values (#341 pattern); the UI hides them.
    - **Q2 no-home path:** "the profil has a home address just no remove priorité de lieu".
      Reading used here: profiles have a home, so this issue only removes the "Priorités de lieu"
      section from the UI. The hidden no-home fallback code is left untouched:
      - the scoring tiers, `src/pipeline/scoring.py:629-631, 1315-1330, 1410-1418`;
      - the France Travail département fallback, `src/pipeline/orchestrator.py:527, 545`;
      - the v1→home migration, `src/geo/profile_migration.py:53-126`.

      As a result the scoring golden does not change. Deleting that code is a follow-up.
    - **Q3 télétravail checkboxes: "Remove them (Recommended)"**. `remote_france` and `hybrid` are
      forced True; `remote_eu` and `remote_worldwide` are forced False. Remote offers placed abroad
      become rejections.
    - **Q4 diploma list: "6 levels (Recommended)"**:
      - Non renseigné
      - CAP/BEP (3)
      - Bac (4)
      - Bac+2 BTS/BUT (5)
      - Bac+3 Licence/Bachelor (6; Bac+4 counts here)
      - Bac+5 Master/Ingénieur (7)
      - Doctorat (8)
    - **Q5 diploma in progress: "Drop it"**. The UI has no in-progress option; only obtained
      diplomas count. The reduction keeps the highest HELD entry (not `in_progress`). An existing
      in-progress entry is honoured only until the next save. The gate's in-progress code stays
      (other callers and tests use it); this change just stops writing such entries.
    - **Q6 multi-entry: "On next save (Recommended)"**. The select shows the highest held level.
      Saving writes exactly one entry, or none for "Non renseigné". Nothing is rewritten at load.
    - **Q7 onboarding: "Fix + add the list (Recommended)"**. `blank()` starts with no education and
      no `max_years` limit. The wizard's profile step shows the "Diplôme le plus élevé" select.
    - **Q8 D4: "Yes, UI-only (Recommended)"**. Remove Parcours professionnel, its false hint and
      the false migration note. Put "Années d'expérience maximum" next to the target levels. No
      ranking change (left to #342).
- Implementation order follows the commit split at the end. Backend comes before the frontend that
  depends on it. Each commit is green on its own.
- Files touched by more than one commit: `frontend/src/pages/Profile.tsx`,
  `frontend/src/locales/fr/translation.json`, `frontend/src/pages/__tests__/ProfileTargets.test.tsx`.
  The commits run in sequence, so they cannot conflict with each other.

## Problem statement

The Profil page asks for settings the search either no longer honours or never read:

- Géographie offers preferred countries, a remote scope (same country / Europe) and remote EU or
  worldwide checkboxes, but the app now targets France only.
- "Priorités de lieu" is ignored as soon as a home is set, and its own hint says so.
- "Modes de travail" only narrows results when "remote only" is ticked.
- "Parcours professionnel" is stored but read by no pipeline stage.
- "Formation" is a list editor of many diplomas (with "in progress" and foreign variants), although
  the education check uses only the highest held level.

The owner wants a shorter page: France plus home plus maximum distance, career target levels with
the maximum years of experience, and one "Diplôme le plus élevé" select that keeps the bac+5 check
working. The onboarding wizard also gives every new user the example profile's diploma (Licence,
level 6) and `max_years: 3`, which the user never chose.

## Evidence (commands + output)

All commands were run from the worktree with `D:/fyjc/Scripts/python.exe`. The probe script and the
prototype copy live in the session scratchpad, not in the change.

1. **Baseline targeted tests**:
   `python -m pytest tests/test_profile_driven_filter.py tests/test_education_in_progress_candidate.py tests/test_education_levels_v2.py tests/test_profile_v2_migration.py tests/test_scoring_config_characterization.py tests/test_api_profile.py -q`
   gives `146 passed in 9.07s`.

2. **Probe of the current behaviour** (`scratchpad/probe343.py`, which loads the shipped example
   profile; a test may not do this, see `tests/test_no_personal_profile_in_tests.py`). Output:
   ```
   shipped example candidate_education: (4, 'level 6 (Licence)', 3)
   locations.include: {'include': ['France', 'Europe']} work_modes: {'allowed': ['remote', 'hybrid', 'on-site']}
   remote Germany (EU scope): Europe allowed=True  France-only=False
   remote Germany, no scope: Europe allowed=True  France-only=False
   onsite Lyon: Europe allowed=True  France-only=True
   extra=forbid -> ValidationError 1 validation error for JobSearchProfile
   ```
   This shows three things:
   - For a profile that lists France (plus Europe), France-only changes only remote offers placed
     abroad, and French offers are unaffected. Profiles with no stored country or extra countries
     see more change (Red Team F1, see Classification).
   - The shipped example carries a Licence (level 6) diploma that onboarding passes on to new users.
   - Removing a field from the model would break existing profile files, which hold every field.

3. **Prototype of the D1/D3 validators** in an exported copy of fe8b8b6 (`git archive HEAD`, run in
   the scratchpad). The forced fields are `preferred_countries`, `allowed_regions`, the four
   `remote_policy` flags and `work_modes`. The full suite `python -m pytest -m "not network" -q`
   was run on that copy and on an unmodified copy:
   - Unmodified copy: `7 failed, 5967 passed, 14 skipped`. All 7 are environment failures of a
     non-git export:
     - gitignore checks in `test_config_files.py` and `test_secret_temp_files.py`;
     - `test_lab_sandbox` AppContainer;
     - the v1 hash tests in `test_upgrade_config_migration.py`;
     - one flaky `test_scanner_routes_event_loop`.
   - Prototype copy: `19 failed, 5955 passed`. These are the same environment failures (without
     the flaky one) plus **13 expected failures**, every one of which pins behaviour the owner
     changed:
     ```
     test_api_geo_location.py::test_put_profile_round_trips_home_radius_and_policy   (remote_eu/hybrid round trip)
     test_api_profile.py::TestPutProfile::test_valid_update_returns_profile          ("Germany" in preferred_countries)
     test_location_distance.py::test_remote_kinds_score_per_policy                   (remote_eu ticked via the profile)
     test_location_distance.py::test_hybrid_is_excluded_when_the_policy_refuses_hybrid (hybrid False via the profile)
     test_profile_driven_filter.py::TestProfileB_FranceAndEurope::test_germany_remote_eu_country_passes
     test_profile_driven_filter.py::TestProfileB_FranceAndEurope::test_germany_remote_eu_scope_passes
     test_profile_driven_filter.py::TestProfileB_FranceAndEurope::test_germany_remote_worldwide_passes
     test_profile_driven_filter.py::TestProfileC_AllWorkModes::test_remote_germany_eu_scope_passes
     test_profile_driven_filter.py::TestProfileC_AllWorkModes::test_remote_germany_eu_country_passes
     test_profile_driven_filter.py::TestBuildFilterConfig::test_location_include_from_profile
     test_profile_driven_filter.py::TestToSemanticInfo::test_empty_profile_uses_defaults ("Europe" default)
     test_profile_pipeline_audit.py::TestWorkModeFilter::test_build_filter_config_passes_work_modes
     test_profile_pipeline_audit.py::TestProfileFieldAudit::test_work_modes_in_filter_config
     ```
     The G-MO-T, rejection-safety, evaluation-runner, scoring-golden and multi-profile tests all
     **passed** under the prototype. Their fixture profiles have `allowed_regions: [Europe]`, which
     gets forced to `[]`, and their recorded results do not move.

4. **Nothing reads `experiences`**:
   `grep -rn "\.experience_years\b\|experience_years(" src` lists only the definition at
   `src/models/profile.py:359-365`, which has no caller. The only reader of `targets.years_override`
   is that same method.

## Root cause

This is not a defect. The profile grew sections the pipeline stopped needing:

- **D1, Géographie.**
  - Fields: `GeographyPreferences.preferred_countries` / `allowed_regions` and
    `RemotePolicy.remote_eu` / `remote_worldwide` (`src/models/profile.py:72-116`).
  - `build_filter_config` builds `locations.include` from countries plus regions
    (`src/pipeline/filter.py:233-235`). "Europe" there makes `matches_location` accept remote
    offers with EU or worldwide scope (`filter.py:459-487`); France only falls through to the
    branch at `filter.py:488-490`.
  - Scoring reads the countries only without a home (`scoring.py:623, 1426-1440`). With a home it
    uses the distance model (`scoring.py:784-790, 842-844`).
  - Other readers:
    - `explain.py:337-343, 628, 658`
    - `ai/prompt.py:30-35`
    - the semantic profile text, `profile.py:404-408` (an empty list embeds "Europe")
- **D2, Priorités de lieu.**
  - Field: `geography.location_preferences`. UI: `frontend/src/pages/Profile.tsx:214-225`, plus
    `LocationPreferencesEditor` (`frontend/src/pages/profile/LocationEditors.tsx:8-206`).
  - Read only when no home is set (see the Q2 reading above).
- **D3, Modes de travail.**
  - Field: `work_modes` (`profile.py:326`).
  - `matches_work_mode` (`filter.py:611-649`) rejects only for a remote-only choice.
  - Explanations test `"remote" in work_modes` (`explain.py:612, 649`).
- **D4, Parcours professionnel.**
  - Field: `experiences` (`profile.py:137-150, 348`). No consumer (Evidence 4).
  - The UI hint "Vos années d'expérience sont calculées à partir de ces dates"
    (`translation.json:1210`) and the migration note "add your experiences: your years of
    experience are computed from them" (`src/models/profile_v2_migration.py:108`) are false.
  - The experience ceiling is `experience.max_years` (`filter.py:298`, `orchestrator.py:893-899`).
    Level checks use `targets.levels` / `stretch` (`src/requirements/career_level.py:185-216`).
- **D5, Formation.**
  - Field: `education: list[EducationEntry]` (`profile.py:153-166`), edited by
    `frontend/src/pages/EducationEditor.tsx`.
  - The gate reads only the highest held entry, `candidate_education`
    (`src/requirements/education.py:888-911`), and the highest in-progress one above it,
    `candidate_education_in_progress` (l.914-937; D13a), wired at `orchestrator.py:876-905`.
  - Onboarding `blank()` (`frontend/src/pages/Onboarding.tsx:19-26`) does not reset `education`
    or `experience.max_years`.
- **Why the fields cannot simply be removed from the model:**
  - Unknown keys are rejected (`profile.py:19`, `extra="forbid"`).
  - Saves write the full model dump (`src/api/routes/profile.py:144`).
  - `load_profile` validates directly without migrating (`filter.py:127-138`).
  - `src/api/routes/jobs.py:1095-1102` silently falls back to an empty profile on a load error.

## Classification & severity

UI/UX feature with a contract change. P2. Complexity medium; regression risk medium.

- Intended decision changes, both following the owner's "French only everywhere ... télétravail
  France only, no Europe" (2026-12-04):
  - (a) A remote offer placed abroad becomes a location rejection.
  - (b) For profiles whose stored countries were empty (the model default, `profile.py:106`) or
    listed other countries besides France (e.g. Switzerland, Luxembourg or Monaco, which the place
    resolver knows as foreign, `src/geo/places.py:320-325`):
    - on-site and hybrid offers confirmed abroad also become rejections. Today an empty
      `locations.include` accepts everything (`filter.py:420-422`), and any listed country is
      accepted (`filter.py:437-440`).
    - Without a home, location scores for foreign places drop from the 0.65/0.75 tier to 0.55
      (`scoring.py:1401-1436`).

  A profile that listed only France, like the shipped default and every fixture profile, sees
  only (a). Red Team probe: stored `[]` → on-site Genève accepted True; `['France']` → False;
  `['France','Switzerland']` → True.
- Small side effects:
  - semantic text "Europe" becomes "France" for profiles that had no country;
  - education reduced on the next save;
  - in-progress diplomas no longer written.

## Proposed solution

1. **Force the D1/D3 values in the model** (#341 pattern), in `src/models/profile.py`:
   - `RemotePolicy`: `field_validator("remote_france", "hybrid", mode="before")` returns True;
     `field_validator("remote_eu", "remote_worldwide", mode="before")` returns False.
   - `GeographyPreferences`: `preferred_countries` default `["France"]`, with a before-validator
     returning `["France"]`. `allowed_regions` validator returns `[]`.
   - `JobSearchProfile.work_modes`: default `["remote", "hybrid", "on-site"]`, with a
     before-validator returning that list. Use the explicit list, not `[]`: the filter result is
     the same, and the explanation texts stay as they are for today's default profile.
   - Validators do not run on defaults, so each default must equal its forced value. Use
     `Field(default_factory=...)` where the default is mutable.
   - Docstrings say what is forced and why (owner decision 2026-12-04). The fields stay in the
     model and API (Q1): old files and old clients still validate.

   `build_filter_config`, scoring, explanations, the LLM prompt and the semantic text read the
   model, so they all see the forced values without any change.
2. **Leave the no-home location code alone** (Q2). Only the UI section goes.
3. **Reduce education to one held entry on save** (Q5, Q6):
   - New pure helper in `src/models/profile.py`:
     `highest_held_education(entries: list[EducationEntry]) -> list[EducationEntry]`.
     - It works on validated entries.
     - Output: `[the entry with the highest level among entries with a level and not in_progress]`,
       or `[]` when there is none. The first such entry wins a tie.
     - The kept entry is unchanged (name, foreign flag, field, institution).
   - `update_profile` (`src/api/routes/profile.py:108-147`) applies it **after** validation, inside
     the existing `try` (Red Team F2):
     `profile = JobSearchProfile(**merged)`, then
     `profile = profile.model_copy(update={"education": highest_held_education(profile.education)})`.
     - Malformed stored education (`null`, a non-list, a non-dict entry, `level: "7"`) still fails
       inside `JobSearchProfile(**merged)` with today's clean 422, never a TypeError/500.
     - `model_copy` does not rerun validators. The forced D1/D3 values are still present because
       they come from the instance that was just validated, and `education` is the only key
       replaced. The written file therefore holds the forced values and at most one entry.
     - Any save (Profil page, onboarding, the review card, another client) writes at most one
       entry.
   - Nothing runs at load. `GET /api/profile`, `load_profile` and the migrations are unchanged, so
     a file with several entries, or an in-progress one, keeps its gate behaviour until the next
     save (Q5, Q6).
   - `candidate_education*` and the gate are not changed.
4. **Remove the false experience note** in `src/models/profile_v2_migration.py:108`
   ("add your experiences…"). The `experiences` field itself stays (Q1, Q8).
5. **Shipped example `config/profile.yaml`.**
   - Set `allowed_regions: []`, so the file matches what loads.
   - Leave `location_preferences` as it is (the Q2 hidden fallback, still read for a fresh install
     with no home) and leave `work_modes` (already all three).
   - Replace the stale profile v2 comment (Red Team F7), `config/profile.yaml:84-85`:
     ```
     # Profile v2 (F5.1): facts and career targets. The matching still reads
     # `experience` and `max_education` above until it moves to these fields.
     ```
     New text:
     ```
     # Profile v2: career targets and the highest held diploma (education, one entry).
     # Countries, regions, remote scope and work modes are forced by the app (France only,
     # all modes); the values below are kept for older versions.
     ```
   - Upgrade safety: `src/upgrade/config_migration.py:55` keeps the v1.0.0 hash. An installed copy
     that still matches it is replaced by the new default; an edited copy is kept. Add no new hash
     now; hashes are added at release time.
6. **Frontend Profil page** (`frontend/src/pages/Profile.tsx`):
   - **Géographie card keeps:** home picker, `homePrompt`, distance slider and strict-distance box.
   - **Géographie card removes:**
     - the preferred-countries `TagList` (l.148-151);
     - the remote-scope `SegmentedControl` (l.153-166);
     - the "Télétravail accepté" checkboxes (l.197-210, plus `REMOTE_POLICY_KEYS` l.19);
     - the "Priorités de lieu" block (l.214-225).
   - **Conditions de travail:** remove the work-mode checkboxes (l.228-232).
   - **Expérience card (v2 branch):** remove the Parcours `ExperienceEditor` (l.266-270). The
     "Années d'expérience maximum" input is **not moved** (Red Team F4). It already renders after
     both branches (l.286-297), so once the editor is gone it directly follows the target levels
     and the stretch switch, which is what Q8 asks for.
   - **Formation card (v2 branch):** replace `EducationEditor` (l.300-304) with the new
     `HighestDiplomaSelect`. Rename the card title "Diplôme".
   - **Clean up:** the unused imports (`TagList`, `SegmentedControl`, `LocationPreferencesEditor`,
     `EducationEditor`, `ExperienceEditor`, `RemotePolicy`) and the `workModeOptions` constant.
7. **New `frontend/src/pages/profile/HighestDiplomaSelect.tsx`**:
   - A `<select aria-label="Diplôme le plus élevé">` with the seven options of Q4.
   - Its `value` is the highest `level` among the entries with a level and not `in_progress`
     (`''` when there is none).
   - On change:
     - `''` → `onChange([])`;
     - the level already shown → `onChange([that held entry])`, keeping its name;
     - any other level N → `onChange([{ id: 'edu-1', qualification: CANONICAL[N], level: N,
       field: null, institution: null, year: null, in_progress: false, foreign: false }])`.
   - `CANONICAL = {3: 'CAP/BEP', 4: 'Bac', 5: 'Bac+2', 6: 'Bac+3', 7: 'Bac+5', 8: 'Doctorat'}`.
     The gate then words the candidate as e.g. "level 7 (Bac+5)" (`education.py:905-906`).
   - The option labels come from i18n `profile.education.highest.options.<n>`.
8. **Delete** `frontend/src/pages/EducationEditor.tsx`, `frontend/src/pages/ExperienceEditor.tsx`,
   and `LocationPreferencesEditor` with its helpers in `LocationEditors.tsx`:
   `LOCATION_STATUSES`, `locationPreferenceLabel`, and the now-unused imports
   `getAllDepartments`, `FrenchDepartment`, `LocationPreference` and `i18n`. `HomePicker` stays.
   - `TagList` and `SegmentedControl` stay exported from their modules (DesignSystem and the
     Switch doc mention them). Removing them is out of scope.
9. **Onboarding** (`frontend/src/pages/Onboarding.tsx`, Q7):
   - `blank()` also sets `education: []` and `experience: { ...p.experience, max_years: null }`.
   - `ProfileStep` shows `HighestDiplomaSelect`, bound to `draft.education`, after the target
     levels.
   - `profileReady` stays as it is (the diploma is optional).
10. **i18n** (`frontend/src/locales/fr/translation.json`):
    - **Remove:**
      - `profile.fields.countries`, `countriesPlaceholder`, `remoteScope`, `remoteScopeHint`,
        `sameCountry`, `europe`, `remoteAccepted`, `remotePolicy.*`, `locationHomeNote`,
        `locationPriorities`, `locationHint`, `workModes`;
      - the whole `profile.location` block (l.1098-1112);
      - `profile.experiences.*` (l.1199-1211);
      - the list-editor keys of `profile.education`: `empty`, `entry`, `qualification`,
        `foreign`, `foreignName`, `level`, `pickLevel`, `inProgress`, `remove`, `add`,
        `levelHelp.*`.
    - **Add** `profile.education.highest.label` = "Diplôme le plus élevé",
      `profile.education.highest.none` = "Non renseigné", and `profile.education.highest.options.3..8`:
      - 3: "CAP / BEP"
      - 4: "Bac"
      - 5: "Bac+2 (BTS, BUT)"
      - 6: "Bac+3 (Licence, Bachelor) — Bac+4 compris"
      - 7: "Bac+5 (Master, diplôme d'ingénieur)"
      - 8: "Doctorat"
    - **Keep and adjust** `profile.education.hint`: offers are compared by level only.
    - **Reword** `profile.fields.homeNotSet`: it currently refers to "vos priorités de lieu
      ci-dessous". New text: "Non renseigné : choisissez votre commune pour que les distances
      soient calculées".
    - **Change** `profile.sections.education` from "Formation" to "Diplôme".
    - **Reword** `onboarding.profile.later` (`translation.json:120`, Red Team F3). It currently says
      "Vous pourrez ajouter vos compétences, postes et diplômes plus tard dans Profil.", which
      becomes false: there are no "postes" any more, and the diploma is now asked in the wizard.
      New text: "Vous pourrez préciser vos compétences et vos autres critères plus tard dans
      Profil."
    - `profile.options.remote/hybrid/on-site` stay (shared option labels).
11. **TS types** (`frontend/src/api/types.ts`): unchanged. The fields still exist in the API.

## Files/components affected

- **Backend:**
  - `src/models/profile.py`: validators, defaults, `highest_held_education`, docstrings.
  - `src/api/routes/profile.py`: call the reduction in `update_profile`.
  - `src/models/profile_v2_migration.py`: drop the false note.
  - `config/profile.yaml`: `allowed_regions: []`, comment.
  - Docstring touch only: `src/api/schemas.py` (the `GeographyIn` / `RemotePolicyIn` comments say
    the values are forced).
- **Frontend:**
  - `frontend/src/pages/Profile.tsx`
  - `frontend/src/pages/Onboarding.tsx`
  - `frontend/src/pages/profile/HighestDiplomaSelect.tsx` (new)
  - `frontend/src/pages/profile/LocationEditors.tsx`
  - `frontend/src/pages/EducationEditor.tsx` (deleted)
  - `frontend/src/pages/ExperienceEditor.tsx` (deleted)
  - `frontend/src/locales/fr/translation.json`
- **Not changed** (they read the forced values through the model): `src/pipeline/filter.py`,
  `scoring.py`, `explain.py`, `location_distance.py`, `src/ai/prompt.py`,
  `src/requirements/education.py`, `gate.py`, `src/geo/profile_migration.py`, the orchestrator.

## Required changes

Estimated changed non-test lines:

| Area | Lines |
|---|---|
| `src/models/profile.py` | ~+55 |
| `src/api/routes/profile.py` | ~+6 |
| `src/models/profile_v2_migration.py` | ~−2 |
| `src/api/schemas.py` (comments) | ~4 |
| `config/profile.yaml` | ~6 |
| `Profile.tsx` | ~−95 / +30 |
| `LocationEditors.tsx` | ~−200 |
| `EducationEditor.tsx` | −85 |
| `ExperienceEditor.tsx` | −59 |
| `HighestDiplomaSelect.tsx` | ~+50 |
| `Onboarding.tsx` | ~+12 |
| `translation.json` | ~−50 / +12 |

Total is about 620. Each item is listed under Proposed solution.

## Tests to add or modify (names + what they assert, which fail before the fix)

**New Python tests:**

- **`tests/test_profile_france_only.py`** (new; uses only in-code profiles, never `config/profile.yaml`):
  - `test_geography_is_france_only_whatever_was_stored`:
    `GeographyPreferences(preferred_countries=["Germany"], allowed_regions=["Europe"])` loads as
    `["France"]` / `[]`. Fails before.
  - `test_remote_policy_is_france_and_hybrid_only`:
    `RemotePolicy(remote_france=False, remote_eu=True, remote_worldwide=True, hybrid=False)` loads
    as `True/False/False/True`. Fails before.
  - `test_work_modes_are_all_on`: `JobSearchProfile(work_modes=["remote"]).work_modes ==
    ["remote","hybrid","on-site"]`, and the default is the same. Fails before.
  - `test_filter_rejects_remote_offers_placed_abroad`: `build_filter_config` gives
    `locations.include == ["France"]`.
    - `matches_location` rejects remote Germany with EU scope and remote Germany without scope.
    - It accepts on-site Lyon and remote with unknown country.
    - Fails before for an `allowed_regions: [Europe]` profile.
  - `test_onsite_offer_abroad_is_rejected_whatever_countries_were_stored` (Red Team F1): run it
    with stored `preferred_countries` `[]` and with `['France','Switzerland']`.
    - On-site with `countries=['Switzerland']` fails `matches_location`.
    - On-site Lyon passes.
    - Fails before: with `[]` everything is accepted, and Switzerland was listed in the other case.
  - `test_semantic_location_is_france`: `JobSearchProfile().to_semantic_info()["location"] ==
    "France"`. Fails before (it is "Europe").
  - `test_old_profile_file_with_every_field_still_loads`: a dict with `allowed_regions: [Europe]`,
    `remote_policy.remote_eu: true`, `work_modes: [remote]`, `location_preferences`,
    `experiences`, and several education entries validates (no `extra="forbid"` error). Its
    education list is left as stored. Passes before; it guards Q1.
- **`tests/test_api_profile.py`**, new tests:
  - `test_put_keeps_only_the_highest_held_diploma`: education Licence 6 + BTS 5 + Master 7
    (in progress) → the file and the response hold only Licence 6. Fails before.
  - `test_put_without_education_field_still_reduces_stored_entries`: same file, payload without
    `education` → one entry. Fails before.
  - `test_put_with_no_held_diploma_writes_none`: only an in-progress entry → `[]`. Fails before.
  - `test_put_over_a_malformed_stored_education_returns_422` (Red Team F2): stored education with
    `level: "7"` in one case and `education: "oops"` in another; the payload has no `education`.
    Expect 422 and an unchanged file. Passes before (422 today); it guards against the reduction
    raising a 500.
  - `test_put_keeps_forced_values_after_the_reduction`: the stored file has
    `allowed_regions: [Europe]`, `remote_eu: true` and two diplomas. After the PUT, the file has
    `allowed_regions: []`, `remote_eu: false`, all work modes and one diploma. Fails before.
  - `test_get_does_not_rewrite_education`: GET over a multi-entry file returns all entries and the
    file is unchanged. Passes before; it guards Q6.
  - `test_in_progress_entry_still_honoured_until_save` lives in
    `tests/test_education_in_progress_candidate.py` (existing, unchanged); it keeps D13a for
    stored files.
- **`highest_held_education` unit tests**, in `tests/test_profile_france_only.py` or
  `tests/test_education_levels_v2.py`:
  - highest held wins;
  - tie → first;
  - level `None` and `in_progress` ignored;
  - empty → `[]`.

  The cases are built as `EducationEntry` instances.

**Python tests to rewrite** (owner-decided behaviour; rewritten to assert the new rule, never
deleted or weakened):

- `test_profile_driven_filter.py`:
  - `TestProfileB_FranceAndEurope` becomes "stored Europe is ignored". The three `*_passes` cases
    become `*_rejected`. The EU-keyword case with an unknown country stays accepted, per the
    existing France-only branch.
  - `TestProfileC_AllWorkModes`: the two remote-Germany cases become rejected.
  - `TestBuildFilterConfig::test_location_include_from_profile` expects `["France"]`.
  - `TestToSemanticInfo::test_empty_profile_uses_defaults` expects "France".
- `test_profile_pipeline_audit.py`: `test_build_filter_config_passes_work_modes` and
  `test_work_modes_in_filter_config` expect the forced three modes.
- `test_location_distance.py`:
  - `test_remote_kinds_score_per_policy` still checks that EU is not ticked through the profile.
    The "ticked" half builds the policy dict directly (`{**_cfg(), "remote_policy":
    {..., "remote_eu": True}}`), so the `assess` scoring rule stays covered.
  - `test_hybrid_is_excluded_when_the_policy_refuses_hybrid` builds its config as a dict the same
    way. It also gains `test_profile_hybrid_is_always_accepted`: through the profile, a hybrid
    offer beyond the radius with `strict_distance` is not excluded.
  - `_profile()` drops its `allowed_regions: [Europe]`, which is now meaningless.
- `test_api_geo_location.py::test_put_profile_round_trips_home_radius_and_policy`: expects the
  forced policy `{remote_france: True, remote_eu: False, remote_worldwide: False, hybrid: True}`;
  home, radius and strict still round-trip.
- `test_api_profile.py::TestPutProfile::test_valid_update_returns_profile`: expects
  `["France"]` instead of "Germany".
- `test_profile_v2_migration.py`: drop any assertion on the "add your experiences" note and assert
  it is absent.
- `test_education_levels_v2.py` (l.138-142 mirror): read `HighestDiplomaSelect.tsx`'s `CANONICAL`
  table instead of `EducationEditor.tsx`. Assertions (Red Team F8):
  - the table's keys == `{3, 4, 5, 6, 7, 8}`;
  - for `'Bac+2'`, `'Bac+3'`, `'Bac+5'`: `bac_plus_to_level(parse_education_level(name)) == key`;
  - `'CAP/BEP'` → `QUALIFICATION_LEVELS['CAP'] == 3`;
  - `'Bac'` → `QUALIFICATION_LEVELS['Bac'] == 4`;
  - `'Doctorat'` → `QUALIFICATION_LEVELS['Doctorat'] == 8`.

  `QUALIFICATION_LEVELS` stays in `src/models/levels.py` with its own test (l.36).

**Frontend tests:**

- `frontend/src/test/apiFixtures.ts:99-105`: set `preferred_countries: ['France']`,
  `allowed_regions: []`, `work_modes` to all three, and remote policy France/hybrid True.
- `frontend/src/pages/__tests__/ProfileTargets.test.tsx`:
  - Replace the education-list tests (l.63-92) with:
    - `shows the highest held diploma`: entries Licence 6 + Master 7 in progress → the select
      shows option 6;
    - `saving a chosen level sends one entry`: choose 7 → the PUT body has
      `education == [{level: 7, qualification: 'Bac+5', in_progress: false, ...}]`;
    - `Non renseigné sends no diploma` → `[]`.
  - Replace the experiences test (l.95-105) with `the page has no Parcours professionnel`.
  - Add `the page has no Pays préférés, Périmètre du télétravail, Télétravail accepté, Priorités de
    lieu, Modes de travail`: the labels are absent; home and the distance slider are present.
  - Add `max years sits in the experience card next to the target levels`. It asserts DOM order:
    the max-years input comes right after the stretch switch, with no Parcours editor in between.
  - All of these fail before, except the DOM-order assertion. That one passes only once the
    editor is removed, and it guards the layout rather than a behaviour (F4).
- `frontend/src/pages/__tests__/Onboarding.test.tsx`:
  - `the profile step starts with no diploma and no years limit`. The test's example profile must
    be changed (Red Team F6): today it has `education: []` (l.12). Set it to
    `education: [{ id: 'edu-1', qualification: 'Licence', level: 6, ... }]` and
    `experience: { ...v1Profile.experience, max_years: 3 }`, so the assertion fails before. The
    saved draft must have `education: []` and `max_years: null`.
  - `choosing a diploma in the wizard saves it`.
  - Both fail before.
- `ProfileReviewCard.test.tsx`: unchanged (it reads levels only).

**Runs:**

- Targeted:
  `python -m pytest tests/test_profile_france_only.py tests/test_api_profile.py tests/test_api_geo_location.py tests/test_profile_driven_filter.py tests/test_profile_pipeline_audit.py tests/test_location_distance.py tests/test_profile_v2_migration.py tests/test_education_levels_v2.py tests/test_education_in_progress_candidate.py tests/test_scoring_config_characterization.py -q`.
- Decision safety:
  `python -m pytest tests/test_g_mo_t_gate.py tests/test_rejection_safety_gate.py tests/test_evaluation_runner.py tests/test_principal_skill_profession_scope.py tests/test_explain.py tests/test_phase2_profile_injection.py tests/test_multilingual_semantic.py -q`.
  All passed under the prototype (Evidence 3).
- Shared code changed: `python scripts/compare_failures.py --run` must print `OK: …`. Its one line
  is reported as evidence.
- Frontend, in `frontend/`: `npm run lint`, `npx tsc -b`, `npm test`.
- Advisory: `ruff check` / `mypy` on the touched lines.

## Migration / compatibility

- **Profile files** (`profile.local.yaml`, the tracked default, test fixtures):
  - They still validate, because every field stays (Q1).
  - Old values are ignored at load. Stored countries other than France, `allowed_regions: [Europe]`,
    remote EU or worldwide ticks, a refused hybrid, and a narrowed `work_modes` load as the forced
    values.
  - The next save writes the forced values. No file is rewritten at load.
  - Documented in the model docstrings and in the PR body.
- **Decision effect by stored countries** (Red Team F1; repeat it in the commit 1 body and the PR
  body):
  - Profiles listing only France: only remote offers placed abroad become rejections.
  - Profiles with no stored country (the old model default) or extra countries: on-site and hybrid
    offers confirmed abroad also become rejections. Without a home, foreign places also score 0.55
    instead of 0.65/0.75.
  - Both effects follow the owner's "French only everywhere" (2026-12-04).
- **What counts as a save** (Red Team F5): confirming the profile-v2 review card is a save. It is
  a review-only `PUT /api/profile` (`frontend/src/api/core.ts:54-55`) that goes through the same
  `update_profile`. So it also reduces education to one held entry and writes the forced values to
  `profile.local.yaml`.
- **Education**: unchanged at load. The first save keeps only the highest held entry (Q6).
  In-progress entries are honoured by the gate only until that save (Q5). An entry with no level
  (a foreign degree whose level was never picked) gives no constraint today and is dropped at save,
  so the result is the same.
- **`experiences` and `years_override`**: kept in the file and the model, unused, not shown. Their
  removal is part of the #276 follow-up.
- **API**: the request and response shapes are unchanged. Behaviour changes in two ways: forced
  values in PUT responses, and education reduced on PUT. `GET` still returns stored values for the
  hidden fields (`ProfileOut` is built from the migrated dict, `routes/profile.py:53-54`). The UI
  no longer shows them; the education select computes the highest held level itself.
- **Upgrade**: the shipped `config/profile.yaml` changes. The v1.0.0 hash
  (`config_migration.py:55`) still marks an unedited installed copy as replaceable. No new hash is
  added until a release.
- **Semantic matching**: the profile embedding text changes only for profiles whose countries
  were empty ("Europe" → "France") or not France. It changes nothing for the shipped default
  (already France).
- **Explanations**: `work_modes` is now always all three. The "Pas indiqué en télétravail complet"
  concern (`explain.py:649`) therefore appears for non-French, non-hybrid offers for every
  profile, as it already does for the default profile. The LLM prompt prints "Preferred countries:
  France" and all three work modes, and no longer prints allowed regions.

## Regression risks

- **Rejections:** remote offers placed abroad (EU scope or no scope) become location rejections.
  For profiles with no stored country, or extra countries, on-site and hybrid offers confirmed
  abroad do too (F1, see Classification). This is owner-decided. G-MO-T, rejection-safety and the evaluation tests showed no movement
  (Evidence 3), but live runs will have slightly fewer accepted offers.
- **Validators on defaults:** if a default differs from its forced value, a profile without that
  key would bypass the validator. Each default equals its forced value, and
  `test_work_modes_are_all_on` / `test_geography_is_france_only…` check the defaults.
- **Strict distance:** `hybrid` forced True means strict distance never excludes hybrid offers
  beyond the radius. On-site offers are still excluded.
- **Lost in-progress diploma:** a student whose only stored diploma is in progress loses the
  "preparing" acceptance after the next save. The gate then has no education constraint, which is
  more lenient. A student with a held Licence plus an in-progress Master keeps Licence: offers
  asking Bac+5 are then rejected instead of flagged. This is owner-decided (Q5).
- **Onboarding reset:** new users start with no education constraint and no years limit until they
  set them. That is intended (Q7).
- **Deleted frontend code:** a stale import or i18n key breaks the build or the tests. `tsc -b`,
  lint and `npm test` catch it.
- **Scoring golden:** untouched by design (Q2). If it changes, the implementation went beyond the
  plan.

## Acceptance criteria

- The Profil page shows no preferred countries, no remote scope, no "Télétravail accepté"
  checkboxes, no "Priorités de lieu", no "Modes de travail" and no "Parcours professionnel".
- It shows home, maximum distance and strict distance; target levels, stretch and "Années
  d'expérience maximum" together; and one "Diplôme le plus élevé" select with the seven Q4 options.
- Any loaded profile filters as France only: `locations.include == ["France"]`, remote policy
  France plus hybrid, all work modes.
- An on-site offer confirmed abroad is rejected whatever countries were stored
  (`test_onsite_offer_abroad_is_rejected_whatever_countries_were_stored`).
- French and distance results are unchanged: the G-MO-T, rejection-safety and scoring-golden tests
  pass unmodified.
- `PUT /api/profile` writes at most one education entry: the highest held, or none. GET and
  pipeline loads do not rewrite the file. The bac+5 check works from the single entry
  (`candidate_education` unchanged).
- Old profile files with every former field still load, through the API GET/PUT and `load_profile`.
- The onboarding draft starts with no education and no `max_years`, and offers the diploma select.
- The false "years computed from experiences" hint and migration note are gone.
- The targeted, decision-safety and frontend runs pass. `compare_failures.py --run` prints
  `OK: …`.

## Out of scope / follow-ups

- Delete the hidden no-home location fallback (`location_preferences` readers in scoring and the
  orchestrator) and then the field. This needs a scoring-golden re-record. Proposed issue.
- Remove the dead fields `experiences`, `years_override`, `preferred_countries`, `allowed_regions`,
  `work_modes`, the remote EU/worldwide flags, and the v1 Profile branch (`Profile.tsx` v1 editors
  and `max_education` select), with a profile v3 migration. Belongs with #276.
- Make `GET /api/profile` return forced values (validate through `JobSearchProfile`). Not needed
  by the UI. Proposed issue only if wanted.
- The education phrasings ("De formation bac+5"): #342 C3. A level-fit ranking from the diploma:
  #342 C1.
- `TagList` / `SegmentedControl` may become unused exports. Leave them.

## Commit split

Each commit leaves the touched area's tests green.

1. `feat(profile): force France-only geography and all work modes`
   - Contents: `src/models/profile.py` validators and defaults, `src/api/schemas.py` comments,
     `config/profile.yaml`.
   - Tests: new `tests/test_profile_france_only.py` (D1/D3 parts), plus the rewritten
     `test_profile_driven_filter.py`, `test_profile_pipeline_audit.py`, `test_location_distance.py`,
     `test_api_geo_location.py`, `test_api_profile.py::test_valid_update_returns_profile`.
   - The body states both decision effects. Remote offers placed abroad are rejected. For profiles
     that stored no country or extra countries, on-site and hybrid offers confirmed abroad are
     rejected too, and without a home foreign places score 0.55 (F1).
   - Refs #343.
2. `feat(frontend): drop countries, remote scope, remote choices, location priorities and work modes`
   - Contents: `Profile.tsx` Géographie / Conditions parts, `LocationEditors.tsx`, i18n keys,
     `apiFixtures.ts`, `ProfileTargets.test.tsx` absence tests.
3. `feat(profile): drop the Parcours professionnel section`
   - Contents: `Profile.tsx` Expérience card (editor removed; `max_years` left in place, F4),
     `ExperienceEditor.tsx` deleted, `profile.experiences.*` i18n, the false note in
     `src/models/profile_v2_migration.py`, the `test_profile_v2_migration.py` assertion, and the
     frontend tests.
   - Backend and frontend share this commit because it is one logical change (the false
     "experiences" claim). It is small.
4. `feat(profile): keep only the highest held diploma when the profile is saved`
   - Contents: `highest_held_education` in `src/models/profile.py`, its call in
     `src/api/routes/profile.py`, and the new API and unit tests.
5. `feat(frontend): one "Diplôme le plus élevé" select on Profil and in onboarding`
   - Contents: `HighestDiplomaSelect.tsx`, `EducationEditor.tsx` deleted, `Profile.tsx` Formation
     card, `Onboarding.tsx` (`blank()` reset plus the select), i18n (including
     `onboarding.profile.later`, F3), the
     `test_education_levels_v2.py` mirror, `ProfileTargets.test.tsx`, `Onboarding.test.tsx`.
   - Body ends with `Closes #343`.

The plan file is included in commit 1.

## Red Team verdict — round 1 (plan)

VERDICT: REQUEST_CHANGES · PLAN_SHA256: 458d3e6446285b19068ee4c9f4a46b3727cec1ad77915d9cd7eb82380181115e · base fe8b8b6

- F1 · medium · forcing `["France"]` also rejects on-site foreign offers for profiles that stored no country or extra countries, and lowers no-home foreign location scores; state it and add `test_onsite_offer_abroad_is_rejected_whatever_countries_were_stored`.
- F2 · medium · reduce education after `JobSearchProfile(**merged)` validation, on validated entries; add `test_put_over_a_malformed_stored_education_returns_422`.
- F3 · medium · reword `onboarding.profile.later` (no "postes", diploma now in the wizard).
- F4 · low · `max_years` input is not moved, it already follows the stretch switch; test DOM order, no "fails before".
- F5 · low · state that confirming the v2 review card (review-only PUT) also reduces education and writes forced values.
- F6 · low · Onboarding test example profile gets `education: [Licence 6]`, `max_years: 3` so it fails before.
- F7 · low · name the stale `config/profile.yaml` v2 header comment and give its new text.
- F8 · low · spell out the `test_education_levels_v2.py` mirror assertion.

## Dispositions — round 1

F1: accepted — fixed in Classification & severity (intended changes (a) and (b), with the probe), Evidence item 2, Migration / compatibility ("Decision effect by stored countries"), Regression risks, Acceptance criteria, Tests (new `test_onsite_offer_abroad_is_rejected_whatever_countries_were_stored`) and Commit split (commit 1 body)
F2: accepted — fixed in Proposed solution step 3 (reduce after validation via `model_copy`, helper typed `list[EducationEntry]`, forced values kept from the validated instance) and Tests (`test_put_over_a_malformed_stored_education_returns_422`, `test_put_keeps_forced_values_after_the_reduction`)
F3: accepted — fixed in Proposed solution step 10 (reword `onboarding.profile.later`) and Commit split (commit 5)
F4: accepted — fixed in Proposed solution step 6 (max-years input not moved) and Tests (DOM-order assertion, not counted as fails-before), Commit split (commit 3)
F5: accepted — fixed in Migration / compatibility ("What counts as a save": the review-card PUT reduces education and writes forced values) and Proposed solution step 3
F6: accepted — fixed in Tests (`Onboarding.test.tsx` example profile gets Licence 6 and `max_years: 3`)
F7: accepted — fixed in Proposed solution step 5 (old comment `config/profile.yaml:84-85` quoted, new text given)
F8: accepted — fixed in Tests (`test_education_levels_v2.py` mirror assertions spelled out)

## Red Team verdict — round 2 (plan)

VERDICT: APPROVE · PLAN_SHA256: 270dd8af85700821af096e706e44a26c521032ee1f226bed4da1446a78c651f6 · base fe8b8b6 · F1–F8 resolved

- F9 · low · cite `frontend/src/api/core.ts:53-54` (not 54-55) for `confirmProfileReview`; cosmetic, left as is to keep the approved text.

Status: Approved for implementation (approved plan text = everything above this verdict block).
