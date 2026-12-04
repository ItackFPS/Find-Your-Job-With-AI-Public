# Plan — issue #337: free-text skill tags match ordinary words

Size: **Medium** (one `src/` package, `src/requirements`, plus the IT preset; additive config-schema
key `requirements.technologies.free_text_context`; about 40 changed non-test lines; the golden file
is regenerated).

## Shared part

- Issue covered: #337 only.
- Worktree: `/home/user/fyj-wt/fyj-337`, detached at `origin/main` 9f33b59.
- Interaction with #338 ("HelloWork staging drops the skills field"): #338 changes the HelloWork
  collector/staging path so staged jobs keep (or lack) a `skills` field. Jobs that still have no
  skills reach the same fallback, `extract_known_technologies` via `src/pipeline/normalize.py:162-164`,
  and get the stricter tagging from this plan. Neither issue edits the other's files, so the two
  changes don't conflict and can land in either order.
- Owner answers used (2026-12-04, chat), quoted:
  - Approach: **"Hybrid (Recommended)"** — "exclude pure-noise words from free-text matching: echo,
    fiber, gin, tokio, next, ts, assembly, groovy, electron, jakarta. Context-gate high-value ones:
    spring, express, rails, play, helm, shell, rest, spark (tagged only when a qualifying word is in
    the same text — e.g. spring with java/kotlin/boot/framework; express with
    node/node.js/nodejs/javascript/typescript; rails with ruby; play with scala/framework; helm with
    kubernetes/k8s/chart(s); shell with bash/linux/unix/script/scripting/powershell; rest with
    api/restful/json; spark with scala/pyspark/hadoop/big data or similar — finalize lists in the
    plan with evidence). api, cloud, apache, sap, ruby stay as today."
  - Golden: **"Yes, regenerate (Recommended)"** — "the free_text diff is the review artefact; list
    expected lost/gained tags per fixture in the plan."
  - Stored tags: **"Let them fade (Recommended)"** — "no backfill."

## Problem statement

Sources with no structured skills field (Indeed, HelloWork, Greenhouse, Lever, JSON-LD) get skill
tags guessed from title + description with the IT technology list. Every known technology except
`go`, `r`, `swift`, `dart` is matched as a bare word with no context. As a result, ordinary words
become skill tags: "Station Shell" → `shell`, "livreur Express" → `express`, "écho doppler" →
`echo`. These false tags show up on the offer page skill chips, in the Stats page top skills, and in
the Skills page graph with its "skills to learn" gaps.

## Evidence (commands + output)

How the prototype was built (Red Team F6), so it can be rerun. `proto.py` imports
`app_technology_vocabulary()` and `_norm` from the worktree. It keeps the vocabulary's existing
`free_text_patterns`, skips the ten owner-listed noise words, and for a gated word requires one
qualifier pattern `(?<![a-z0-9])<qualifier>(?![a-z0-9])` to match the same normalized text. It
then compares the result with the golden's `free_text` for each of the 167 cases, after asserting
that today's `extract_known_technologies` equals the pinned golden output. `probes.py` prints
old/new tags for the sentences below. `kept.py` lists the golden cases that keep a gated tag, and
the qualifier that keeps it. The scripts lived in the session scratchpad and are not part of the
change; the new tests reproduce the probes.

Prototype run with the owner's lists, from the worktree:
`python /tmp/claude-0/s/750632309686/scratchpad/probes.py`. The `old=` values come from today's
`extract_known_technologies`. The `new=` values come from a prototype of this plan's rules. The
prototype is a scratch file, not part of the change.

```
'écho doppler'                         old=['echo']                  new=[]
'fiber to the home'                    old=['fiber']                 new=[]
'Station Shell'                        old=['shell']                 new=[]
'livreur Express'                      old=['express']               new=[]
'play time, temps de rest'             old=['play', 'rest']          new=[]
'cloud et API'                         old=['api', 'cloud']          new=['api', 'cloud']   (owner: stays)
'Spring menu, next week'               old=['next', 'spring']        new=[]
'Helm, Rails de guidage'               old=['helm', 'rails']         new=[]
'Gin tonic et tokio hotel'             old=['gin', 'tokio']          new=[]
'TS ligne 5, Electron libre, assembly générale, Groovy party, Jakarta'
                                       old=['assembly','electron','groovy','jakarta','ts'] new=[]
'Spark plug mécanicien'                old=['spark']                 new=[]
'Play a key role in our framework'     old=['play']                  new=[]   (with "play framework", see below)
'Développeur Java Spring Boot'         old=new=['java', 'spring', 'spring boot']
'Node.js / Express.js'                 old=new=['express', 'express.js', 'node.js']
'Développeur Node / Express'           old=new=['express']
'shell scripting et bash'              old=new=['bash', 'shell']
'Expérience Linux et shell'            old=new=['linux', 'shell']
'API REST'                             old=new=['api', 'rest']
'Helm charts sur Kubernetes'           old=new=['helm', 'kubernetes']
'Ruby on Rails'                        old=new=['rails', 'ruby', 'ruby on rails']
'Développeur Ruby / Rails'             old=new=['rails', 'ruby']
'Scala Play Framework'                 old=new=['play', 'scala']
'Data engineer Scala / Spark'          old=new=['scala', 'spark']
'PySpark et Spark'                     old=new=['spark']
'Spring Framework' / 'Kotlin + Spring' old=new=[...,'spring']
'Next.js et React'                     old=['next','next.js','react'] new=['next.js','react']
'Station Shell, description du poste'  new=[]   ("script" does not match inside "description")
'Rails engineer'                       old=['rails']                 new=[]   (no qualifier: accepted loss)
```

Golden impact: `python /tmp/claude-0/s/750632309686/scratchpad/proto.py` compares the 167 golden
cases (`tests/fixtures/technology_vocabulary/golden.json`, `free_text`). It first asserts that the
prototype's baseline equals the pinned output, then prints only the cases whose tags change:

```
138 'Rails engineer' lost ['rails'] gained []
151 'Technicienne Assembly' lost ['assembly'] gained []
```

Golden cases that keep a gated tag, and the qualifier that keeps it
(`/tmp/claude-0/s/750632309686/scratchpad/kept.py`):

```
78  'Développeur Backend Node.js Junior'            rest  <- api
86  'Développeur Web Junior – Stack Ruby on Rails'  rails <- ruby
108 'Technical Writer – API Documentation'          rest  <- api
135 'Java / Spring Boot'                            spring <- java, boot
136 'Spring Boot Developer'                         spring <- boot
161 'Data engineer Scala / Spark'                   spark <- scala
162 'Ingénieur Ruby on Rails'                       rails <- ruby
```

## Root cause

`src/requirements/vocabulary.py:98-102` builds `free_text_patterns`. There is one context-free
pattern `(?<![a-z0-9])<token>(?![a-z0-9])` for every known technology (languages + families +
platforms), minus `free_text_excluded`. `extract_known_technologies`
(`src/requirements/principal_skill.py:107-121`) returns every token whose pattern matches. The
preset (`config/presets/it.yaml:371`) excludes only `go, r, swift, dart`. Family members such as
`express`, `spring`, `echo`, `next`, `ts` and platforms such as `shell`, `rest`, `helm` are ordinary
English/French words. Nothing in the vocabulary format lets a word be tagged only in an IT context.

Consumers checked:

- `extract_known_technologies` has one runtime caller: `src/pipeline/normalize.py:164`, called only
  when the job has no skills and the profile has a technology list (IT).
- `free_text_patterns` is read only by `extract_known_technologies`.
- `scripts/build_technology_vocabulary_golden.py:130` (golden builder) and
  `tests/test_technology_vocabulary_equivalence.py:70` pin the free-text output.
- The requirements gate (title/description checks, AI "known" check) does not read
  `free_text_excluded` or `free_text_patterns`, so it is unaffected.
- Since #338 (b0b8e82), `src/pipeline/normalize.py::description_skills()` wraps the call, and
  `tag_missing_skills()` applies it to staged HelloWork offers. Both pick up the new rule with no
  change.
- Stored `Job.skills` (which these tags fill) are read further downstream:
  - deterministic scoring `skills_match` (`src/pipeline/scoring.py:1697`);
  - the filter's `description_include` fallback for descriptions longer than 2000 chars
    (`src/pipeline/filter.py:790`);
  - personalization (`src/personalization/engine.py:261`);
  - the semantic matching text (`src/semantic/semantic_matching.py:175`);
  - full-text search indexing (`src/storage/sqlite.py:213`);
  - the requirements extractor, which lists them with UNKNOWN importance and no penalty
    (`src/requirements/extractor.py:476`).

  Removing a false tag can therefore lower `skills_match` or a personalization signal for an
  offer, or rarely make a `description_include` filter fail on a very long description. This is
  the intended direction: the tag was wrong. It takes effect only when an offer is normalized
  again, and the gate is unaffected.

## Classification & severity

Bug (data quality of derived skill tags), P3 / low severity. The tags are wrong for IT profiles only.
They skew the skill chips, Stats and Skills pages, and, because stored skills feed several later
stages (see Root cause, "Consumers checked"), they also nudge scoring, personalization, semantic
text and search. They never drive the requirements gate.

- Complexity: low–medium.
- Regression risk: low. The change only affects free-text tagging, and the key is additive.

## Proposed solution

The owner's "Hybrid" approach, kept entirely in configuration:

1. **Exclusion.** Add the pure-noise words to the existing `free_text_excluded`: `echo, fiber, gin,
   tokio, next, ts, assembly, groovy, electron, jakarta`. Multi-word and dotted forms are separate
   known tokens and still match: `next.js`, `nextjs`, `typescript`, `spring boot`, `express.js`,
   `ruby on rails`. `asm` (a variant of `assembly`) stays matchable: it is not an ordinary word,
   and the owner did not list it.
2. **Context gate.** Add a new preset key `requirements.technologies.free_text_context`, a mapping
   `token: [qualifier, ...]`. A token listed there is tagged only when the same text (title +
   description) also contains at least one of its qualifiers. Qualifiers are normalized like tokens
   (`_norm`: lower case, no diacritics) and matched with the same boundaries,
   `(?<![a-z0-9])…(?![a-z0-9])`, on the same normalized text. One precompiled alternation per token
   is built once per vocabulary, in `__post_init__`.
3. **Final qualifier lists**, from the owner's lists plus the evidence above:
   - `spring: [java, kotlin, boot, framework]` — owner list as given.
   - `express: [node, node.js, nodejs, javascript, typescript, js]` — the owner list plus `js`, so
     "Express.js"/"Express JS" texts keep `express` as today.
   - `rails: [ruby]` — owner list.
   - `play: [scala, akka, play framework]` — **deviation**: the phrase `play framework` replaces the
     bare `framework`. With the bare word, "Play a key role in our framework" kept `play` (probe
     above). `akka` is Play's sibling in the `scala` family.
   - `helm: [kubernetes, k8s, chart, charts]` — owner list.
   - `shell: [bash, linux, unix, script, scripts, scripting, powershell, zsh]` — the owner list plus
     the plural `scripts` and `zsh`. Boundary matching keeps `script` from matching inside
     "description" (probe above).
   - `rest: [api, apis, restful, json]` — the owner list plus the plural `apis`.
   - `spark: [scala, pyspark, hadoop, databricks, big data, big-data, bigdata, hive, hdfs, kafka]` —
     the owner's "or similar" list plus `databricks, hive, hdfs, kafka`, the usual Spark ecosystem
     words, and the spellings `big-data`/`bigdata` (Red Team F3).
   - `api, cloud, apache, sap, ruby` are unchanged (owner).
4. **Semantics, documented in the it.yaml header:**
   - Absent key, or a value that is not a mapping: today's behaviour.
   - A single string counts as a one-qualifier list (`shell: bash` = `shell: [bash]`), as
     everywhere `_words` parses a list.
   - An entry whose qualifier list has no usable word (empty, wrong type) is ignored: the word is
     tagged as today. To never tag a word, use `free_text_excluded`. This matches the module's
     tolerant parsing ("wrong types are dropped, never raise").
   - `free_text_excluded` wins over `free_text_context`.
   - A context entry for a word that is not a known technology has no effect.
   - The key affects only free-text skill tagging, never the gate.
5. **Merge** (`merge()`, several gate presets or the app's merged list): qualifier lists are unioned
   per token, in first-seen order, like `attached_suffix`. A token gated by any preset stays gated;
   another preset can only add qualifiers. `free_text_excluded` stays a union.

"User/local overrides": presets are plain files in `config/presets/` (no `*.local.yaml` layer
exists for presets; `src/discovery/presets.py:165-176`).

- A user who edits `it.yaml` or adds a custom preset gets the semantics above.
- A preset copied from an older `it.yaml` has no `free_text_context` and keeps today's tagging,
  apart from the words it still lists in `free_text_excluded`.
- A strategy-bundle `config_dir` without `presets/` falls back to the app's presets
  (`technology_vocabulary`, unchanged).

## Files/components affected

- `src/requirements/vocabulary.py` — new field, its parsing, merge, and the derived context
  patterns.
- `src/requirements/principal_skill.py` — `extract_known_technologies` applies the context gate;
  docstring updated.
- `config/presets/it.yaml` — `free_text_excluded` extended, new `free_text_context`, header comment.
- `tests/fixtures/technology_vocabulary/golden.json` — regenerated (2 `free_text` entries removed).
- Tests: a new `tests/test_free_text_skill_tags.py`, `tests/test_preset_vocabulary.py` (preset
  merge), `tests/test_normalize.py` (pipeline integration).

No change to `src/pipeline/normalize.py`, `src/discovery/presets.py`, the API, the DB or the
frontend.

## Required changes

1. `src/requirements/vocabulary.py`
   - `TechnologyVocabulary`: new init field `free_text_context: tuple[tuple[str, tuple[str, ...]],
     ...] = ()`. New derived field `free_text_context_patterns: dict[str, re.Pattern[str]]`
     (init=False), built in `__post_init__` for each entry with at least one qualifier:
     `re.compile(r"(?<![a-z0-9])(?:" + _alternation(quals) + r")(?![a-z0-9])")`.
     `free_text_patterns` keeps its type and contents. The class docstring and the it.yaml
     reference already cover the key meanings; add a one-line field comment.
   - `parse_technologies`: `free_text_context=tuple(_context_items(raw.get("free_text_context")))`.
     The new helper reuses `_alias_items`' shape: a dict, keys `_norm`-ed, values via `_words`,
     and entries with no words dropped.
   - `merge`: `context: dict[str, tuple[str, ...]]` built with `_merge_words` per token, in
     first-seen order, as for `attached_suffix`; pass `free_text_context=tuple(context.items())`.
2. `src/requirements/principal_skill.py::extract_known_technologies`: return
   `sorted(token for token, pattern in v.free_text_patterns if pattern.search(norm) and
   ((ctx := v.free_text_context_patterns.get(token)) is None or ctx.search(norm)))`, where
   `v = resolve_vocabulary(vocabulary)`. Add the context rule to the docstring. No technology word
   in code: `test_src_requirements_holds_no_technology_word_list` must stay green.
3. `config/presets/it.yaml`
   - `free_text_excluded: [go, r, swift, dart, echo, fiber, gin, tokio, next, ts, assembly, groovy,
     electron, jakarta]`.
   - `free_text_context:` with the eight lists from Proposed solution §3.
   - Header lines for `free_text_context`: meaning; qualifier normalization/boundaries; an empty
     list is ignored; excluded wins; merge unions qualifiers; affects only tagging.
   - Keep LF line endings.
4. Regenerate the golden. First check hash-seed independence, as the builder docstring requires:
   `for s in 0 1 2; do PYTHONHASHSEED=$s python scripts/build_technology_vocabulary_golden.py --out
   <scratch>/golden-$s.json; done`, then `cmp` the outputs. Then write
   `tests/fixtures/technology_vocabulary/golden.json`. The expected diff is the `free_text` list
   only. Every other key (`cases`, `claims`, `gmot_cases`, `gmot_skill_sets`, `known_technologies`,
   `negative_probes`, `results`, `skill_sets`) stays byte-identical:
   - case 138 `Rails engineer`: entry `[138, ["rails"]]` removed (lost `rails`, no qualifier);
   - case 151 `Technicienne Assembly`: entry `[151, ["assembly"]]` removed (lost `assembly`, excluded);
   - no gained tags; `known_technologies` still has 150 words.

   Any other diff means the plan is wrong: stop and report.

## Tests to add or modify (names + what they assert, which fail before the fix)

New `tests/test_free_text_skill_tags.py`. It uses the app's vocabulary
(`extract_known_technologies(text)`, default list) and `parse_technologies`/`merge` on inline dicts.
It needs no DB and no profile.

- `test_ordinary_words_are_not_tagged[...]`, parametrized over the issue's probes and the new
  noise probes: "écho doppler", "fiber to the home", "Station Shell", "livreur Express",
  "play time, temps de rest", "Spring menu, next week", "Helm, Rails de guidage",
  "Gin tonic et tokio hotel", the TS/Electron/assembly/Groovy/Jakarta sentence,
  "Spark plug mécanicien", "Play a key role in our framework",
  "Station Shell, description du poste". Asserts `[]`. **Fails before.**
- `test_api_and_cloud_stay_as_today`: "cloud et API" → `['api', 'cloud']`. Passes before and
  after: it guards the owner's "stay as today".
- `test_it_context_keeps_the_tags[...]`, parametrized with expected lists from Evidence: Java Spring
  Boot, Node.js / Express.js, Node / Express, shell scripting et bash, Linux et shell, API REST,
  Helm charts sur Kubernetes, Ruby on Rails, Ruby / Rails, Scala Play Framework, Scala / Spark,
  PySpark et Spark, Spring Framework, Kotlin + Spring. Passes before and after (recall guard).
- `test_excluded_words_keep_their_multiword_forms`: "Next.js et React" → `['next.js', 'react']`;
  "Développeur TypeScript" → `['typescript']`. **Fails before** (the first case tags `next`).
- `test_free_text_context_is_parsed_tolerantly`: `parse_technologies` with
  `{"languages": {...}, "platforms": ["shell"], "free_text_context": {"Shell": ["BASH", "Écho"],
  "x": [], "y": 3}}`. Asserts:
  - the key is normalized, `("shell", ("bash", "echo"))`;
  - a single string value (`{"helm": "kubernetes"}`) gives `("helm", ("kubernetes",))`;
  - the empty and wrong-type entries are dropped;
  - a non-mapping value (a list) gives `()`.

  **Fails before** (unknown attribute).
- `test_absent_context_key_keeps_todays_tagging`: a vocabulary with `platforms: [shell]` and no key
  tags "Station Shell" → `['shell']`. Passes before and after: it pins backward compatibility.
- `test_context_gates_a_word_until_a_qualifier_appears`, on a parsed inline vocabulary:
  - "Station Shell" → `[]`;
  - "Shell et bash" → `['bash', 'shell']`, when `bash` is also a platform;
  - "Shell bashful" → `[]` (qualifier boundary).

  **Fails before.**
- `test_excluded_wins_over_context`: a token both excluded and gated is never tagged, even with a
  qualifier. It passes before the fix too: the parser ignores the unknown key there, and the
  exclusion already exists. It pins the precedence rule for after the fix.
- `test_merge_unions_qualifiers_and_keeps_a_gate`: A `{shell: [bash]}`, B `{shell: [linux]}`, C
  without the key. `merge([A, C])` still gates `shell`. `merge([A, B])` tags with either qualifier.
  Qualifier order is first-seen. **Fails before.**

`tests/test_preset_vocabulary.py`:

- `test_the_it_preset_gates_ambiguous_free_text_words` (new): `IT.technologies` has a context entry
  for each of `spring, express, rails, play, helm, shell, rest, spark`, and the ten noise words in
  `free_text_excluded`. **Fails before.**
- `test_two_gate_presets_merge_their_free_text_context` (new; `_preset_dir` + `technology_vocabulary(_DEVOPS, cfg)`):
  two custom presets each gate `shell` with a different qualifier; the merged vocabulary accepts
  either. **Fails before.**

`tests/test_normalize.py::TestSkillsAndDates`:

- `test_ordinary_words_get_no_description_tags` (new): raw `{"title": "Caissier", "description":
  "Station Shell, livraison Express"}` with `app_technology_vocabulary()` → `skills == []`.
  **Fails before.**
  After #338 the same test also asserts that `tag_missing_skills([job], app_technology_vocabulary())`
  leaves an empty-skills `Job` with the same text at `[]` (the staged HelloWork path).
- Existing `test_it_technology_list_still_tags_the_description` (SAP) must stay green, unmodified.

`tests/test_technology_vocabulary_equivalence.py`: no code change. It pins the regenerated golden
and must pass unmodified (`known_technologies` still 150).

Commands:

- `python -m pytest tests/test_free_text_skill_tags.py tests/test_preset_vocabulary.py tests/test_normalize.py tests/test_technology_vocabulary_equivalence.py -q`
- then `python scripts/compare_failures.py --run` (shared vocabulary code).

## Migration / compatibility

- Config schema: additive key. Absent key = today's behaviour; existing custom presets keep working.
  The extended `free_text_excluded` affects only the shipped `it.yaml`, or a user's copy once it
  is updated.
- No DB migration and no backfill (owner: "Let them fade"). Stored skills of existing jobs keep the
  old tags until the job is normalized again by a later collection run. Offers that are not
  collected again keep them until they expire.
- No API or frontend contract change. `TechnologyVocabulary` gains fields with defaults, so the
  positional/keyword construction in tests and `merge` is unaffected.

## Regression risks

- Further accepted recall losses (Red Team F4): "Développeur Spring", "Développeur Rails",
  "Expert Helm" and "Spark Streaming" carry no qualifier, so they lose `spring`/`rails`/`helm`/
  `spark` when the rest of the offer has none either. "Développeur Groovy/Grails" loses `groovy`
  and "Jakarta EE" loses `jakarta` (both excluded words). The requirements gate still sees
  `spring`/`rails` in titles through `framework_languages`.
- Recall loss on terse texts. A title like "Rails engineer", or a description saying only "Spark"
  with no ecosystem word, loses the tag. This is accepted by the owner's design and visible in the
  golden diff (case 138).
- Residual false positives: English IT-ish texts can still tag a gated word, e.g. "the rest of the
  team builds APIs" → `rest`, or "Express delivery … Node of the network" → `express`. These need
  both a gated word and a qualifier in the same offer. They are rare and accepted. A tighter rule,
  such as proximity, is a possible follow-up.
- Lost tags for excluded framework names (`electron`, `jakarta`, `groovy`, `gin`, `echo`, `fiber`,
  `tokio`, `ts`, `next`, `assembly`). Owner-decided; the multi-word forms still match.
- Performance: one extra precompiled regex search per gated token, only when the token already
  matched. Negligible.
- Hash-seed nondeterminism: qualifier lists keep their order (tuples) and tags are sorted. The
  golden builder's three-seed check covers this.

## Acceptance criteria

1. All probes in Evidence give the `new=` result through `extract_known_technologies` with the
   app's vocabulary, and through `normalize_job` for an IT vocabulary.
2. `api`, `cloud`, `apache`, `sap`, `ruby` are tagged as before.
3. Without `free_text_context`, a vocabulary tags exactly as before. Merge unions qualifiers;
   exclusion wins.
4. The golden `free_text` diff is exactly: case 138 and case 151 removed. Nothing else in
   `golden.json` changes. The equivalence test passes.
5. No technology word appears in `src/requirements` code (existing guard test green).
6. Targeted tests and `compare_failures.py --run` report `OK`.

## Out of scope / follow-ups

- Backfill or re-tagging of stored jobs (owner: let them fade).
- Title role words (`title_role_words`: développeur, engineer, expert, …) as an extra qualifier, which
  would recover "Développeur Spring", "Expert Helm" and similar (F4).
- Proximity/window-based context (gated word within N words of its qualifier) if residual false
  positives show up.
- Context-gating of `api`, `cloud`, `apache`, `sap`, `ruby` (owner: stay as today).
- #338 (HelloWork staging skills): separate issue; no conflict (see Shared part).

## Commit split

1. `feat(requirements): add free_text_context to technology vocabulary`. Covers `vocabulary.py`,
   `principal_skill.py`, the parse/merge/gate tests in `tests/test_free_text_skill_tags.py` (inline
   vocabularies only) and `tests/test_preset_vocabulary.py::test_two_gate_presets_merge_their_free_text_context`.
   It.yaml is unchanged, so the golden is unchanged and the equivalence test stays green.
2. `fix(requirements): stop tagging ordinary words as free-text skills`. Covers `config/presets/it.yaml`,
   the regenerated `golden.json`, the app-vocabulary probe tests,
   `test_the_it_preset_gates_ambiguous_free_text_words`, the `test_normalize.py` test, and this plan
   file. Body ends with `Closes #337`.

## Red Team verdict — round 1 (plan)

- Verdict: APPROVE (size medium) · PLAN_SHA256 c3435af3fdc2aeb85e9b4cba8aba14827bfbee02f5e18522647785ef759e350a · base 9f33b59
- F1 · completion · medium — "don't gate or score" is wrong: stored skills feed scoring skills_match (scoring.py:1697), filter description_include fallback past 2000 chars (filter.py:790), personalization (engine.py:261), semantic text (semantic_matching.py:175), FTS (sqlite.py:213), extractor UNKNOWN importance (extractor.py:476). Document the (intended) effect.
- F2 · completion · low — golden: every key except `free_text` is byte-identical (list was incomplete).
- F3 · completion · low — spark qualifier `big data` misses "big-data"/"bigdata".
- F4 · completion · low — list further accepted recall losses ("Développeur Spring", "Développeur Rails", "Expert Helm", "Spark Streaming", "Groovy/Grails", "Jakarta EE").
- F5 · completion · low — a single string qualifier counts as a one-qualifier list (`_words`).
- F6 · completion · low — describe how the prototype was built so it can be rerun.
Medium/low findings do not block (size medium); they are addressed during implementation and answered in "Dispositions — round 1".

## Dispositions — round 1

F1: accepted — fixed in Classification & severity and Root cause ("Consumers checked": scoring skills_match, filter description_include fallback, personalization, semantic text, FTS, extractor UNKNOWN importance; intended direction, only after re-collection, gate unaffected)
F2: accepted — fixed in Required changes §4 (every golden key except `free_text` byte-identical)
F3: accepted — fixed in Proposed solution §3 (spark qualifiers add `big-data`, `bigdata`)
F4: accepted — fixed in Regression risks (listed losses) and Out of scope / follow-ups (title role words as qualifier)
F5: accepted — fixed in Proposed solution §4 and Tests (`test_free_text_context_is_parsed_tolerantly` asserts the single-string form)
F6: accepted — fixed in Evidence (how the prototype was built)
