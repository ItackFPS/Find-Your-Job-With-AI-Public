# #266 AC2/AC3 — Move the IT technology word list to `config/presets/it.yaml`: plan

Base: `origin/main` 8985d0f. Follow-up of #266 (no separate issue; the owner asked for it in chat on
2026-12-03). Review level: full (Red Team reviews this plan and the implementation).

**One-sentence goal.** The requirements gate's technology word list (programming languages,
language families, platform tools, framework→language links, title role words, skill aliases and
the special rules for "R" and ".NET") moves from `src/requirements/principal_skill.py` into
`config/presets/it.yaml`. Code keeps only the matching algorithm. **No decision changes for any
profile** — proved by a characterization test written before the move.

## Background for a newcomer

- The pipeline has a *requirements gate* (`src/requirements/`). One of its checks rejects a job
  whose title names a technology the candidate lacks ("Développeur Rust" for a Python profile), and
  penalises or rejects jobs whose description insists on such a technology. It also corroborates
  technologies that the optional local AI claims.
- These checks use one word list, today hard-coded as Python tables in `principal_skill.py`.
- Since #266 (commits 6fd9eb7, 79419a2, b260b9b; ADR 0029) these checks run only for profiles whose
  line-of-work *preset* sets `requirements.technology_gate: true`. A preset is a YAML file under
  `config/presets/` that applies to a profile when the profile's `target_domains` contains one of its
  `applies_to_domains`. Only `it.yaml` ships. `technology_gate_applies(profile, config_dir)` in
  `src/discovery/presets.py` returns that boolean. The orchestrator and the evaluation runner pass it
  to `RequirementExtractor(technology_gate=...)`.
- #266 acceptance criteria: AC2 "Vocabulary moved to presets/config where it applies only to
  matching profiles"; AC3 "A test fails on profession-specific vocabulary in `src/`"; AC4 "G-MO-T
  goldens unchanged unless the owner approves a change". The earlier batch deferred AC2/AC3 to this
  follow-up.

## Owner answers (2026-12-03, quoted)

- Q1 scope: **"Main list only (Recommended)"**. Move `_CORE_LANGUAGES`, `_LANGUAGE_FAMILIES`,
  `_PLATFORM_TECH_OK_FOR_IT_GENERALISTS`, `_FRAMEWORK_TO_LANGUAGE`, the title role words, the skill
  aliases and the ambiguous free-text tokens. `_GENERIC_NON_TECH_TOKENS`, `_DOMAIN_FAMILY_SYNONYMS`
  and `_TECHNICAL_CONTEXT_CUES` stay in code (follow-up).
- Q2 fallback: **"Use the app's list (Recommended)"**. A preset that enables the gate but carries no
  list uses the list of the app's own shipped presets (`DEFAULT_CONFIG_DIR/presets`) and logs a
  warning.
- Q7: **"Yes, close #266 (Recommended)"**. The last commit body has `Closes #266`.
- Review: **"Full review"**: plan and implementation both get a Red Team review.

Orchestrator decisions on technical points. The rule is no behaviour change.

- Q3: keep today's behaviour. Families and aliases in the AI "known" check apply to every profile.
  When no gate preset applies, they come from the union of the shipped presets.
- Q4: option (ii). Move the R and .NET rules exactly, with extra config keys as needed and no
  widening. Prove identical results on the G-MO-T, benchmark and profession-scope tests, plus an
  old-vs-new equivalence test over a set of titles.
- Q5: an AST string-literal scan of `src/requirements/*.py`, with the exact exclusions stated.
- Q6 (strategy manifest does not hash presets): out of scope, listed as a follow-up. The
  `*.local.yaml` preset loading and the misleading platform-list comment are follow-ups too.

## Shared part

Single issue, single worktree. Implementation order is the commit split at the end. No other open
batch issue is known to touch these files; the implementer re-checks `git log origin/main` for
`src/requirements/`, `src/discovery/presets.py` and `config/presets/it.yaml` before starting.

---

## Problem statement

Profession-specific (IT) vocabulary still lives in `src/requirements/principal_skill.py`. Since #266
it only *acts* on profiles whose preset enables `requirements.technology_gate`. But it is still code,
not configuration:

- a user cannot see or adjust it;
- a preset for another trade cannot carry its own list;
- #266 AC2 and AC3 are unmet, which keeps #266 open.

## Evidence (commands + output)

Baseline, worktree as cwd, `<py>` = the scratchpad venv python. `<py> -c "import src;print(src.__file__)"`
prints a path inside the worktree.

```
<py> -m pytest -q tests/test_principal_skill_profession_scope.py tests/test_requirement_benchmark.py \
  tests/test_preset_vocabulary.py tests/test_hard_filter_profile_adaptability.py \
  tests/test_requirements_gate_llm_upgrade.py
198 passed in 2.56s
```

Table sizes today (`principal_skill.py`): 26 languages, 13 families with 86 members, 34 platform
tokens, `KNOWN_TECHNOLOGIES` = 150 tokens, 146 free-text patterns.

An AST scan of string constants in `src/requirements/*.py` (docstrings skipped) for any word-list
token of three characters or more. This is the prototype of the AC3 test; script at
`scratchpad/inv/scan.py`. Hits outside `principal_skill.py`:

```
extractor.py:157 [_LLM_EXTRACTION_PROMPT] ['c++', 'cloud', 'ios', 'java', 'javascript', 'kubernetes', 'php', 'postgresql']
extractor.py:810 [_TECHNICAL_CONTEXT_CUES] ['api']
llm_corroboration.py:46 [_GENERIC_NON_TECH_TOKENS] ['api']
llm_corroboration.py:47 [_GENERIC_NON_TECH_TOKENS] ['cloud']
```

Hits inside `principal_skill.py`, grouped by enclosing top-level name: `_CORE_LANGUAGES` 57,
`_LANGUAGE_FAMILIES` 97, `_PLATFORM_TECH_OK_FOR_IT_GENERALISTS` 34, `_extract_tech_tokens_from_title`
17 (`_FRAMEWORK_TO_LANGUAGE`, R patterns), `_normalize_user_skills` 9, `_AMBIGUOUS_FREE_TEXT_TOKENS`
2, `_NET_COMPOUND_TITLE_PATTERN` 1.

Check of the YAML block in "Proposed solution §1" against the current tables. The block was parsed
with `yaml.safe_load` from this plan file and compared in Python:

- `languages` == `_CORE_LANGUAGES`, same key order: `True True`;
- `families` == `_LANGUAGE_FAMILIES`, same key order: `True True`;
- `platforms` == `_PLATFORM_TECH_OK_FOR_IT_GENERALISTS`: `True`.

The role-word list was compiled as `\b(?:…)\b` and compared with `_TITLE_ROLE_WORDS` on the 22 words
plus 13 near-misses ("developpr", "developpeurs", "devs", "leader", "experte", "development", …): no
difference.

Normalization tags non-IT offers with IT words today:
`normalize_job("indeed", {"title":"Infirmier de bloc","description":"...Excel et SAP..."}).skills` →
`['sap']`. This plan must **keep** that behaviour; per-line-of-work tagging is a separate owner-decided
issue.

## Root cause

When #266 restricted the checks to IT profiles, the owner chose to keep the list in code for that
batch ("Word list: keep in code now … moving it to config/presets/it.yaml becomes a separate
follow-up issue", integration-2026-12-02 plan). The items that are still in code (line numbers in
`src/requirements/principal_skill.py`):

| Item | Line | Used by |
|---|---|---|
| `_CORE_LANGUAGES` (canonical → spelling variants) | 70-97 | title loop :348, `.net` lookup :399, `extractor.py:251-256` (description path), `KNOWN_TECHNOLOGIES` |
| `_LANGUAGE_FAMILIES` (known parent → covered techs) | 106-159 | `_user_knows_tech` :311, `_expand_known_tokens` :410, `KNOWN_TECHNOLOGIES` |
| `_PLATFORM_TECH_OK_FOR_IT_GENERALISTS` | 164-175 | **only** `KNOWN_TECHNOLOGIES` (its comment claims a gating role it does not have) |
| `_FRAMEWORK_TO_LANGUAGE` (spring/rails/flutter) | 377-383 | title extraction |
| `_ROLE_NOUNS_PATTERN` + "lead" = `_TITLE_ROLE_WORDS` | 243-261 | title role-word check :346 |
| R rules (`r_patterns`, `canonical == "r"` skip) | 350, 363-374; `extractor.py:254` | title extraction, description path |
| `.NET` glued to a role word (`_NET_COMPOUND_TITLE_PATTERN`, `_CORE_LANGUAGES[".net"]`) | 328-333, 395-402 | title extraction |
| skill aliases in `_normalize_user_skills` | 270-291 | gate, extractor, `llm_corroboration` |
| `_AMBIGUOUS_FREE_TEXT_TOKENS` (go, r, swift, dart) | 219 | `extract_known_technologies` |
| `KNOWN_TECHNOLOGIES`, `_FREE_TEXT_TOKEN_PATTERNS` (built at import) | 197, 221-225 | `is_skill_label` (Stats/Skills pages), `extract_known_technologies` (normalize fallback) |

## Classification & severity

- Type: architecture/config (completes #266 AC2/AC3).
- Severity: P2.
- Intended behaviour change: none.
- Complexity: medium.
- Regression risk: medium. Eligibility decisions of IT profiles depend on an exact move, and
  normalization and the gate are hot paths.
- Contract changes:
  - the config schema gains `requirements.technologies` in presets;
  - `DiscoveryPreset` gains a field;
  - public functions in `principal_skill.py` gain an optional `vocabulary=` argument, and existing
    call forms keep working;
  - the module constant `KNOWN_TECHNOLOGIES` is removed. No code imports it; only docstrings name it.

## Proposed solution

### 1. Data: a new `requirements.technologies` block in `config/presets/it.yaml`

The tables are copied verbatim, in the same order. Order matters: the reasons list order follows
the language order.

```yaml
requirements:
  technology_gate: true
  technologies:
    languages:            # canonical: [spelling variants]   (was _CORE_LANGUAGES, same order)
      rust: [rust]
      go: [go, golang]
      kotlin: [kotlin]
      swift: [swift]
      java: [java]
      scala: [scala]
      elixir: [elixir]
      erlang: [erlang]
      haskell: [haskell]
      ocaml: [ocaml]
      clojure: [clojure]
      c++: [c++, cpp, c/c++]
      "c#": ["c#", csharp, c sharp]
      .net: [.net, dotnet, dot net, asp.net, .net core, .net framework]
      ruby: [ruby]
      dart: [dart]
      cobol: [cobol]
      perl: [perl]
      lua: [lua]
      groovy: [groovy]
      assembly: [assembly, asm]
      vba: [vba]
      fortran: [fortran]
      abap: [abap]
      sap: [sap]
      r: [r]
    families:             # a profile skill (key) covers these techs (was _LANGUAGE_FAMILIES, same order and members)
      python: [django, flask, fastapi, celery, sqlalchemy, pytorch, tensorflow, keras, sklearn, scipy, pandas, numpy, jupyter, airflow, mlflow]
      javascript: [react, react.js, reactjs, angular, angularjs, vue, vue.js, vuejs, nuxt, nuxt.js, nuxtjs, svelte, jquery, next.js, nextjs, next, express, express.js, electron, typescript, ts]
      node.js: [express, fastify, nestjs, nest.js, next.js, nextjs]
      php: [laravel, symfony, wordpress, drupal, magento, prestashop, yii, codeigniter, zend]
      typescript: [react, angular, vue, next.js, nextjs, nuxt]
      java: [spring, spring boot, springboot, hibernate, jakarta, quarkus, micronaut, maven, gradle]
      ruby: [rails, ruby on rails, sinatra]
      scala: [spark, akka, play]
      kotlin: [spring, ktor, android]
      swift: [ios, swiftui, uikit, xcode]
      dart: [flutter]
      go: [gin, echo, fiber]
      rust: [actix, tokio, wasm]
    platforms: [docker, kubernetes, k8s, terraform, ansible, helm, git, linux, bash, shell, aws, azure, gcp, cloud,
                elasticsearch, redis, kafka, rabbitmq, postgresql, mysql, mongodb, sqlite, nginx, apache,
                graphql, rest, api, ci/cd, cicd, jenkins, gitlab, github, n8n, airflow]
    framework_languages:  # a framework in the title implies its language (was _FRAMEWORK_TO_LANGUAGE)
      spring: java
      spring boot: java
      springboot: java
      rails: ruby
      flutter: dart
    title_role_words:     # a title language counts only if the title has one of these whole words
      [developpeur, developpeus, developpeuse, developper, developer, ingenieur, ingenieure, engineer,
       programmeur, programmeus, programmeuse, programmer, architecte, architect, technicien,
       technicienne, expert, specialiste, specialist, consultant, dev, lead]
    role_adjacent_languages:    # too short to match alone: only next to these role words or slash-paired
      r:
        role_words: [develope, developer, ingenieur, engineer, developpeur]
        slash_partners: [python]
    attached_suffix_languages:  # also matched glued to a role word ("Développeur.net")
      .net:
        role_words: [developpeur, developer, ingenieur, engineer, expert, specialiste, specialist, lead,
                     architect, architecte, programmeur, programmer, consultant, technicien]
    skill_aliases:        # a profile skill also counts as these spellings (was _normalize_user_skills)
      javascript: [js]
      typescript: [ts]
      node.js: [nodejs, node]
      vue.js: [vue, vuejs]
      "c#": [csharp]
      .net: [dotnet]
    free_text_excluded: [go, r, swift, dart]   # never tagged from descriptions (ordinary words)
```

How the regex alternatives became the plain word lists above:

- Titles are normalized with `_norm` (NFD, combining marks removed, lower-case) **before** any role
  match, so `[eé]` is always `e`.
- `_ROLE_NOUNS_PATTERN` + "lead" expands exactly to these whole words:
  - `d[eé]veloppeur` → developpeur;
  - `developpeuse?` → developpeus, developpeuse;
  - `d[eé]veloppeu?r` → developpeur, **developper** (the French verb; it matches today and is kept);
  - `ingenieure?` → ingenieur, ingenieure;
  - `programmeuse?` → programmeus, programmeuse;
  - `dev\b` → dev;
  - the other alternatives are literal words.
- Under `\b(?:…)\b` with `search`, the order of the alternatives cannot change whether a match
  exists: the engine backtracks through every alternative.
- R (`principal_skill.py:363-370`): patterns 3 and 5 are `role\s+r\b(?!&)` and patterns 4 and 6 are
  `\br\b(?!&)\s+role\b`. Their role words, `developer?|ing[eé]nieur|engineer` plus `developpeur`, are
  the list above (`developer?` = develope, developer). Patterns 1 and 2 are `\br\s*/\s*python\b` and
  `\bpython\s*/\s*r\b(?!&)`.
- .NET (:328-333): the regex has no leading `\b`, and `architect(?:e)?` = architect, architecte.

### 2. Code: `src/requirements/vocabulary.py` (new, stdlib + `re` only, no `src` imports)

- `@dataclass(frozen=True, eq=False) class TechnologyVocabulary`.
  - Fields: `languages: tuple[tuple[str, frozenset[str]], ...]` (ordered), `families` (same shape),
    `platforms: frozenset[str]`, `framework_languages: tuple[tuple[str, str], ...]`,
    `title_role_words: tuple[str, ...]`, `role_adjacent: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...]`,
    `attached_suffix: tuple[tuple[str, tuple[str, ...]], ...]`,
    `skill_aliases: tuple[tuple[str, tuple[str, ...]], ...]`, `free_text_excluded: frozenset[str]`.
  - It precomputes in `__post_init__` (`object.__setattr__`), once per vocabulary:
    - `known_technologies` (same formula as `_build_known_technologies`: language canonicals and
      variants, family keys and members, platforms);
    - the free-text patterns (known minus `free_text_excluded`);
    - the role-word regex `\b(?:w1|w2|…)\b` (re.I, words escaped);
    - per role-adjacent language, the 4 patterns: `\b(?:roles)\s+TOK\b(?!&)`,
      `\bTOK\b(?!&)\s+(?:roles)\b`, and per slash partner `\bTOK\s*/\s*P\b` and `\bP\s*/\s*TOK\b(?!&)`
      (all re.I);
    - per attached-suffix language, `(?:roles)` + `re.escape(tok)` + `\b(?![a-z0-9.])` (re.I).
  - `(?!&)` (protects "R&D") and the `(?![a-z0-9.])` guard are structural regex, not vocabulary, so
    they stay in code.
  - **Empty lists never produce a pattern (F1).** `\b(?:)\b` matches any string, so an empty
    alternation would make every title "have a role" or match `.net` in "planet.net". Rules:
    - a pattern is built only from non-empty word lists;
    - if `title_role_words` is empty there is no role regex, and `has_role` is always False;
    - a role-adjacent language contributes its two role patterns only if its `role_words` is
      non-empty, and its slash patterns only for its non-empty `slash_partners`;
    - an attached-suffix language with empty `role_words` contributes no pattern;
    - every word in every pattern (role words, the token, partners, the suffix) goes through
      `re.escape`;
    - empty strings are dropped while parsing.
  - **Variants stay unordered sets (`frozenset`, F2).** Do not iterate them in YAML order. Today
    `_extract_skill_importance` (`extractor.py:347-445`) collects positions with
    `for variant in variants` over a `set`. When one language has several variants at different
    positions, Signal 3, Signal 4 and the snippet depend on set iteration order, and so on
    `PYTHONHASHSEED`. The Red Team reproduced a Golang/go description that is a penalty under some
    seeds and a hard reject under others. Keeping `frozenset` preserves today's behaviour exactly,
    random part included. Fixing that dependence is a separate proposed issue (see Out of scope), not
    part of this no-behaviour-change move.
  - The vocabulary keeps `languages` etc. as ordered tuples of `(key, frozenset)`. **Key** order
    (YAML order = today's dict order) is preserved, because the order of reasons follows it; only
    the members are sets.
- `parse_technologies(raw: object) -> TechnologyVocabulary | None`. It returns `None` when the block
  is absent, not a mapping, or has no non-empty `languages`; callers then apply the fallback. Values
  go through the same tolerant coercion as `presets.py` (`_str_list` style): wrong types are dropped,
  never raise. Every word is normalized with the same `_norm` (moved into `vocabulary.py`;
  `principal_skill._norm` stays as an alias because `llm_corroboration` and `extractor` import it).
- `merge(vocabs) -> TechnologyVocabulary`: union with first-seen key order and union of member sets.
  For one vocabulary it is the identity (same content and order). Per key (F6):
  - `languages`, `families`, `skill_aliases`: key order first-seen, member sets unioned;
  - `framework_languages`: the **first-seen** mapping of a framework wins;
  - `role_adjacent` / `attached_suffix`: per language, `role_words` and `slash_partners` unioned;
  - `title_role_words`, `platforms`, `free_text_excluded`: unioned.
- `EMPTY` vocabulary constant (no words).

### 3. Loading: `src/discovery/presets.py`

- `DiscoveryPreset` gains `technologies: TechnologyVocabulary | None = None`. `_parse_preset` fills it
  from `requirements.technologies`, importing `vocabulary` lazily. This is the same cache and the same
  tolerant parsing as every other preset key.
- New `app_technology_vocabulary() -> TechnologyVocabulary` (`lru_cache`): `merge` of the
  `technologies` of all presets in `load_presets(DEFAULT_CONFIG_DIR)` that carry one. If none carries
  one, it returns `EMPTY` and logs a warning once.
- New `technology_vocabulary(profile, config_dir=None) -> TechnologyVocabulary | None`.
  - It uses the same domain resolution and presets-folder fallback as today's
    `technology_gate_applies`: `<config_dir>/presets` when that folder exists, else `DEFAULT_CONFIG_DIR`.
    That fallback covers strategy bundles, which hold only `filters.yaml` and `scoring.yaml`.
  - If no matching preset has `technology_gate: true` → `None`.
  - Else → `merge` of each matching gate preset's `technologies`. A gate preset whose `technologies` is
    `None` contributes `app_technology_vocabulary()` and logs
    `WARNING "Preset %s enables requirements.technology_gate but has no usable requirements.technologies.languages — using the app's list"`.
    This is the owner's Q2 answer. The wording says "usable … languages" (F12) because
    `parse_technologies` also returns `None` for a block that has families but no languages.
- `technology_gate_applies(profile, config_dir)` stays, reimplemented as
  `technology_vocabulary(...) is not None`. Existing callers and tests keep working.

### 4. Use: `src/requirements/principal_skill.py`

- The tables, `_ROLE_NOUNS_PATTERN`, `_TITLE_ROLE_WORDS`, `_NET_COMPOUND_TITLE_PATTERN`,
  `_AMBIGUOUS_FREE_TEXT_TOKENS`, `KNOWN_TECHNOLOGIES` and `_FREE_TEXT_TOKEN_PATTERNS` are deleted.
- `_vocab(v)` returns `v if v is not None else app_technology_vocabulary()`; the import of
  `src.discovery.presets` is lazy, inside the function. The lazy import avoids an import cycle:
  `src.discovery/__init__` → registry → collectors → `src.pipeline.normalize` → `principal_skill`.
- The same algorithm, parameterized:
  - `_normalize_user_skills(skills, vocabulary=None)` reads aliases from `skill_aliases`.
  - `_user_knows_tech(canonical, variants, user_norm, vocabulary=None)` and
    `_expand_known_tokens(user_norm, vocabulary=None)` read `families`.
  - `_extract_tech_tokens_from_title(title_norm, vocabulary)` runs, in this order:
    1. the language loop, skipping role-adjacent languages, only when `has_role`;
    2. the role-adjacent patterns, **not** gated by `has_role`, as today;
    3. `framework_languages`, only when `has_role`; dedupe by canonical, which with the shipped data
       equals today's tuple comparison because `java`/`ruby`/`dart` have exactly the variants
       `{java}`/`{ruby}`/`{dart}`;
    4. attached-suffix languages when that canonical is not already found, not gated by `has_role`,
       as today.

    In steps 2-4 (F6), variants = `languages[lang]` when the language is present there, else
    `frozenset({lang})`. With the shipped data every such language is present, with the same
    variants as today.
    A vocabulary without `r` or `.net` simply has no such rule: there is no `KeyError`.
  - `detect_missing_principal_skills(title, skills, vocabulary=None)` and `..._with_or(...)` gain the
    optional argument. Existing two-argument calls use the app vocabulary, which is exactly today's
    behaviour.
  - `extract_known_technologies(text, vocabulary=None)` and
    `is_skill_label(value, *, technologies_only, vocabulary=None)` use
    `vocabulary.known_technologies` / the free-text patterns. Callers (`normalize.py`,
    `api/routes/jobs.py`, `api/routes/skills.py`, `skillgraph/graph.py`) stay **unchanged**: no
    profile is available there, and the app vocabulary equals today's tables.
- `_COMPILED_PATTERN_CACHE` / `_cached_search` are unchanged. They are keyed by pattern string, so
  they stay correct, and their size is bounded by the vocabulary.

### 5. Use: `extractor.py`, `llm_corroboration.py`, callers

- `RequirementExtractor(..., technology_gate: bool = True, vocabulary: TechnologyVocabulary | None = None)`.
  `self._vocab = vocabulary or app_technology_vocabulary()`.
  - It is used for `_effective_core_languages`, which skips role-adjacent languages (generalizing
    `canonical != "r"`), only when `technology_gate`.
  - It is used for `detect_missing_principal_skills_with_or(..., vocabulary=self._vocab)`.
  - It is also used for the alias/family "known" checks (`_normalize_user_skills`,
    `evaluate_llm_tech_claim`) for **every** profile. This is Q3: a non-IT profile gets the app
    vocabulary, the same as today's code tables.
- Exhaustive list of the extractor call sites that must receive `self._vocab` (F7). Missing one
  silently falls back to the app list: identical for the shipped config, but wrong for a custom
  preset.

  | `extractor.py` line (8985d0f) | Call |
  |---|---|
  | 250 | `self._user_skills_norm = _normalize_user_skills(user_skills)` |
  | 251-256 | `_effective_core_languages` (languages, role-adjacent skip, `_user_knows_tech`) |
  | 294 | `detect_missing_principal_skills_with_or(...)` |
  | **536** | `user_norm = _normalize_user_skills(self._user_skills)` in `_parse_llm_response` (easy to miss) |
  | 601 | `evaluate_llm_tech_claim(...)` (principal technologies) |
  | 669 | `evaluate_llm_tech_claim(...)` (`_build_llm_skill`) |

  `grep -n "_normalize_user_skills\|_user_knows_tech\|evaluate_llm_tech_claim\|detect_missing_principal" src/requirements/*.py`
  after the change must show a `vocabulary` argument on every call outside the defining functions.
- `llm_corroboration.evaluate_llm_tech_claim(..., vocabulary=None)` passes it to `_user_knows_tech`.
- `orchestrator.py:866-873` and `evaluation/runner.py:145,176`:
  `vocab = technology_vocabulary(profile, config_dir)` and
  `RequirementExtractor(..., technology_gate=vocab is not None, vocabulary=vocab)`.

## Files/components affected

| File | Change |
|---|---|
| `config/presets/it.yaml` | add `requirements.technologies`; header comment documents the keys and the fallback |
| `src/requirements/vocabulary.py` | new: dataclass, parser, merge, `_norm` |
| `src/requirements/principal_skill.py` | delete tables; parameterize helpers (about −190 / +60 lines) |
| `src/discovery/presets.py` | new field, `technology_vocabulary`, `app_technology_vocabulary`; gate flag derived |
| `src/requirements/extractor.py` | `vocabulary` param; docstring mentions of `_CORE_LANGUAGES` |
| `src/requirements/llm_corroboration.py` | `vocabulary` param passed to `_user_knows_tech` |
| `src/pipeline/orchestrator.py`, `src/evaluation/runner.py` | pass the vocabulary (3-4 lines each) |
| `tests/fixtures/technology_vocabulary/golden.json` + `tests/test_technology_vocabulary_equivalence.py` | new (commit 1) |
| `scripts/build_technology_vocabulary_golden.py` | new (commit 1): the committed golden generator (F3) |
| `docs/architecture.md` | line 129 names `KNOWN_TECHNOLOGIES` (commit 3, F9) |
| `tests/test_preset_vocabulary.py` | new tests (commit 2) |
| `docs/adr/0029-profession-agnostic-discovery.md` | replace "The word list itself still lives in `src/requirements` …" |

Size: about 8 non-test files and roughly 400 changed non-test lines, of which about 250 are the data
moving from Python to YAML. That is at the CLAUDE.md §11.8 threshold, which this plan states up front.
Not touched: `normalize.py`, `api/routes/*.py`, `skillgraph/graph.py`, `gate.py`, `models.py`,
prompts.

## Required changes

1. Commit 1: characterization fixture, test and committed generator (below), green on unchanged code.
2. Commit 2: §1-§5 of the proposed solution, AC3 and loader tests, and two comment fixes:
   - The it.yaml header gets the new keys, the fallback rule and two warnings (F10):
     - role-adjacent tokens and partners are matched with `\b`, so they must start and end with a
       word character (an entry like `c#` would never match there);
     - `free_text_excluded` affects only the normalization skill tagging, not the gate.
   - The comment at `principal_skill.py:40-44`, which names `_CORE_LANGUAGES` as "a static table", is
     updated to "the vocabulary" (F9).
3. Commit 3: ADR 0029 text; `docs/architecture.md:129`, which names `KNOWN_TECHNOLOGIES`, updated to
   "the known-technology set of the IT preset" (F9); this plan file; body `Closes #266`.

## Tests to add or modify

**Commit 1: `tests/test_technology_vocabulary_equivalence.py` + `tests/fixtures/technology_vocabulary/golden.json`.**

This is a characterization test written *before* the move. It must stay **byte-for-byte unmodified**
in commit 2.

- Corpus:
  - every title and description of `tests/fixtures/evaluation/datasets/*/jobs.jsonl`, globbed in
    **sorted** order so case indices are stable. That is **122 distinct jobs** (F5): the six G-MO-T
    `jobs.jsonl` files are byte-identical (md5 `345156148422701a926a15145a6b6f7b`, 72 jobs each,
    read once), plus the 50 synthetic jobs;
  - about 40 hand-written edge titles: "Développeur R", "R Developer", "Python/R analyst",
    "R / Python", "Ingénieur R&D", "Développeur.net", "Xdeveloppeur.net", "Lead .NET Core",
    "ASP.NET developer", "Développer en Java", "Développeuse Kotlin", "Programmeuse Scala",
    "Tech Lead Java / React", "Java / Spring Boot", "Spring Boot Developer", "Flutter dev",
    "Rails engineer", "C/C++ ingénieure", "Responsable Go-to-Market", "Golang dev",
    "Consultant SAP", "Chef de projet SAP", "PHP ou Java développeur", "Java or Python developer",
    "Développeur Node.js / Vue.js", "Développeur C#", "dot net developer", ".NET Framework expert",
    "Spécialiste Cobol", "Technicienne Assembly", …
- Skill sets:
  - `[]`, `["python","javascript"]`, `["java"]`, `["php"]`, `["c#",".net"]`, `["ruby"]`,
    `["node.js","vue.js","typescript"]`;
  - each of the six G-MO-T profiles' `target_skills`, run over the shared 72 G-MO-T jobs.
- Assertions, each against the fixture:
  1. `detect_missing_principal_skills_with_or(title, skills)` (hard list and OR list, **order
     included**);
  2. `RequirementExtractor(skills, technology_gate=True)._extract_heuristic(job)`:
     `principal_skill_mismatches`, `title_or_alternatives`, and `(skill, importance, is_principal)`
     of `skills`;
  3. `extract_known_technologies(title + " " + description)`;
  4. the sorted known-technology set: `is_skill_label(v, technologies_only=True)` is True for every
     word in the fixture's saved list and False for negative probes (F11, corrected by F13). The
     negative probes are 20 non-technology words, the aliases that appear only in `skill_aliases`
     (`js`, `node`, `nodejs`), and the role words `developpeur`, `engineer`, `lead`. All of these
     give False on 8985d0f. The aliases `ts`, `vuejs`, `csharp` and `dotnet` are also family members
     or language variants (`principal_skill.py:83-84,115,121`), so they are known technologies today
     and belong to the saved positive list.

     Verified on 8985d0f with the scratchpad venv:
     `python -c "from src.requirements.principal_skill import is_skill_label as f; ..."` →
     `js False · ts True · node False · nodejs False · vuejs True · csharp True · dotnet True · developpeur False · engineer False · lead False`.

     This catches skill-only aliases or role words leaking into `known_technologies`;
  5. `evaluate_llm_tech_claim(name, ...)` outcome for alias and family cases ("js", "django", "vue",
     "spring", "flutter", "rust" with profiles `["javascript"]`, `["python"]`, `["java"]`), so the
     Q3 "known" behaviour is pinned.
- **Generator and lifetime (F3, option a, orchestrator decision): the test is permanent.**
  - The generator is committed with commit 1 as `scripts/build_technology_vocabulary_golden.py`.
    It writes `tests/fixtures/technology_vocabulary/golden.json`.
  - It calls only the public entry points listed in assertions 1-5. Their call forms are the same
    before and after the move, so the same script runs on both trees.
  - Exact command, from the repo root:
    `for s in 0 1 2; do PYTHONHASHSEED=$s python scripts/build_technology_vocabulary_golden.py --out /tmp/golden-$s.json; done`.
    The three files must be identical (`cmp`). Then
    `python scripts/build_technology_vocabulary_golden.py --out tests/fixtures/technology_vocabulary/golden.json`.
  - **Seed check (F2):** the three runs under `PYTHONHASHSEED` 0, 1 and 2 must give identical
    output. Any case that differs between seeds is removed from the corpus (an explicit exclusion
    list in the generator) and listed in commit 1's body. The Red Team measured 122 jobs × 7 skill
    sets as stable under 10 seeds, so none is expected among the dataset jobs.
  - The test's docstring and the generator's docstring both say: "Regenerate only together with an
    owner-approved change of the word list in config/presets/it.yaml; the diff of golden.json is
    then part of the review."
  - The test reads the shipped `config/presets/it.yaml` (through the app vocabulary). A user who
    edits their local copy will see this test fail. That is intended: the test pins the shipped list.
  - The test itself has no regeneration switch; regeneration is only the explicit script run above.
  - Target size: under 1 MB, storing only non-empty results by case index.
- **Proof that the fixture matches the old code:** commit 1 is green on the unchanged tree.
  Re-running the generator on the parent of commit 2 is an optional extra check.
- Fails before the fix: n/a. It is a characterization test, green before and after; it fails if
  commit 2 changes any result.

**Commit 2: additions to `tests/test_preset_vocabulary.py`.** Each one fails on the commit-1 tree.

- `test_the_it_preset_carries_the_technology_word_list`: asserts that `IT.technologies` is not None,
  `rust` is among its languages, `django` is in the `python` family, `developpeur` is a title role
  word, `r` is role-adjacent and `.net` is attached-suffix.
  Before the fix: no `technologies` attribute.
- `test_src_requirements_holds_no_technology_word_list` (AC3).
  - What it scans: an AST walk of every `src/requirements/*.py`, collecting `str` constants. It skips
    docstrings (the first statement of a module, class or function) and constants inside these
    top-level assignments only: `extractor._LLM_EXTRACTION_PROMPT` (prompt examples deliberately
    mixed by owner decision on #266), `extractor._TECHNICAL_CONTEXT_CUES` and
    `llm_corroboration._GENERIC_NON_TECH_TOKENS` (Q1: stay in code, follow-up).
  - Tokens: every language canonical name and variant, family key and member, platform and
    framework key from `IT.technologies`, of three characters or more.
  - A hit means the token occurs as a whole token (`(?<![a-z0-9])tok(?![a-z0-9])`) in a lower-cased
    constant.
  - It also asserts that the token set is non-empty, so the test cannot pass vacuously.
  - The exclusion matches the top-level target name of both `ast.Assign` and `ast.AnnAssign` (F8):
    `_GENERIC_NON_TECH_TOKENS: frozenset[str] = …` at `llm_corroboration.py:44` is an `AnnAssign`.
  - Title role words and skill aliases are **not** scanned. They occur legitimately in other gate
    rules, e.g. `'lead'` at `career_level.py:93` and `'ingenieur'` at `education.py:52`, and short
    aliases (`js`, `ts`) are under three characters.
  - Some scanned tokens are common words (`next`, `rest`, `play`, `echo`, `express`, `spring`,
    `shell`). On failure the message lists `file:line`, the enclosing top-level name and the token,
    and says: "move it to the preset, or add the top-level name to the exclusion list with a reason".
  - Before the fix: fails, with 217 hits in `principal_skill.py` (Evidence) and an empty token set.
- `test_gate_preset_without_word_list_uses_the_apps_list`. Setup: a `tmp_path/presets/custom.yaml`
  with `applies_to_domains: [devops]`, `requirements: {technology_gate: true}` and no list, plus a
  copy of `filters.yaml`. Asserts that `technology_vocabulary(JobSearchProfile(target_domains=["devops"]), tmp_path)`
  has the same `known_technologies` as `app_technology_vocabulary()`, and that the warning is logged
  (caplog).
- `test_a_preset_word_list_replaces_the_apps_list`. A tmp preset with
  `languages: {zig: [zig]}, title_role_words: [developer]`. Asserts that "Zig Developer" yields `zig`
  and "Rust Developer" yields `[]` with that vocabulary.
- `test_two_gate_presets_merge_their_lists`: union of two tmp presets.
- `test_non_gate_profile_gets_no_vocabulary`: `technology_vocabulary(nurse profile, CONFIG)` is
  `None`, and `technology_gate_applies` is still False.
- `test_vocabulary_without_r_or_dotnet_rules_does_not_crash`: a vocabulary without those keys,
  title "Développeur.net R developer", gives no exception.
- `test_empty_role_word_lists_match_nothing` (F1). Fails on a naive implementation, which returns
  `['java']` / `.net`:
  - a vocabulary with `languages: {java: [java]}` and no `title_role_words` gives `[]` for
    "Responsable logistique java";
  - a vocabulary with `languages: {.net: [.net]}` and an attached-suffix `.net` entry with empty
    `role_words` gives no `.net` for "commercial planet.net";
  - a role-adjacent `r` with empty `role_words` and no partners gives `[]` for "Analyste r confirme".

**Unchanged and must stay green:** `test_principal_skill_profession_scope.py`, `test_requirement_benchmark.py`,
`test_hard_filter_profile_adaptability.py`, `test_requirements_gate_llm_upgrade.py`,
`test_g_mo_t_gate.py` (G-MO-T goldens, AC4), `test_hard_filter_*.py`, `test_api_jobs_stats.py`,
`test_skill_graph.py`, `test_preset_vocabulary.py` (existing tests).

**Runs:** targeted files first. Then `python -m pytest -m "not network" -q`. Known Linux baseline:
semantic-model tests fail because the model download is blocked; compare against a run of the same
command on 8985d0f. Optional timing: `scripts/profile_requirements_gate.py` before and after, to
report, not to gate.

## Migration / compatibility

- Shipped `it.yaml` gets the block, so IT profiles have identical decisions (proved by commit 1's
  test plus G-MO-T).
- A user's edited or copied `it.yaml`, or a custom preset, that has `technology_gate: true` but no
  `technologies` gets the app's shipped list plus a warning. This is identical to today, where the
  list was code (Q2).
- A preset with `technologies` but without `technology_gate: true` does nothing for the gate. The
  flag stays the only switch. Its list still joins the app vocabulary used by the normalize fallback
  and the Stats/Skills pages only if it lives under `DEFAULT_CONFIG_DIR/presets`.
- Strategy bundles and lab replays use the same presets-folder fallback as today.
- Removed public name `KNOWN_TECHNOLOGIES`: `grep -rn KNOWN_TECHNOLOGIES src tests scripts` shows no
  import outside `principal_skill.py`; docstrings in `api/routes/jobs.py` and `principal_skill.py`
  get updated.
- No DB, API or profile schema change.

## Regression risks

1. **Silent change of IT decisions** from a transcription slip (a missing variant, `developper`,
   order). Mitigations: the commit-1 golden over 122 distinct real-shaped jobs and about 40 edge
   titles (F5), the G-MO-T goldens, and the benchmark tests. A related risk is variants stored in an
   ordered type, which would silently change the seed-dependent description path; variants must stay
   `frozenset` (F2, §2), and the golden is checked under three hash seeds.
2. **YAML parsing surprises.** `"c#"` must be quoted, because `#` after a space starts a comment;
   keys like `.net`, `c++` and `ci/cd` are plain scalars. The golden test catches any loss.
3. **Performance.** The vocabulary is built once per config directory (`lru_cache`), never per job,
   and compiled patterns live on the vocabulary. Normalization calls `app_technology_vocabulary()`,
   which is a cached call.
4. **Import cycle** if `principal_skill` imports `src.discovery` at module level. Mitigation: lazy
   import, and `vocabulary.py` has no `src` imports.
5. **Hidden consumers of the private helpers** (`_user_knows_tech`, `_normalize_user_skills`).
   Mitigation: new parameters are optional with app-vocabulary defaults; there are no other callers
   (grep in Evidence).
6. **Broken shipped `it.yaml`** (unreadable or without the block). The gate then finds no technology
   and a warning is logged. This is the documented degradation; no crash, per CLAUDE.md §5.

## Acceptance criteria

- [ ] `src/requirements/` contains no technology word list. The AC3 test passes and failed on the
  commit-1 tree.
- [ ] `config/presets/it.yaml` carries the list. It applies to the gate only for profiles whose
  matching preset enables `requirements.technology_gate` (AC2).
- [ ] `test_technology_vocabulary_equivalence.py` is identical between commits 1 and 2, and green on
  both.
- [ ] The G-MO-T, benchmark and profession-scope tests are green and unmodified (AC4).
- [ ] A gate preset without a list uses the app's list and logs a warning.
- [ ] The full `not network` suite has no new failure versus 8985d0f.
- [ ] ADR 0029 describes where the list lives. #266 is closed by commit 3.
- [ ] AC3 is met for the requirements gate: the test scans `src/requirements/*.py` (orchestrator
  Q5). IT words remaining elsewhere in `src/` are out of scope and listed as follow-ups:
  `src/esco/loader.py` seed terms, `src/pipeline/scoring.py:183-184,324`,
  `src/pipeline/filter.py:60-61`, and the `src/ai/prompt.py` examples (owner: mixed by design). The
  owner's answers ("Main list only", "close #266") stand; the orchestrator decided not to ask again
  (F4).
- [ ] Empty word lists in a custom preset match nothing (F1 test). The golden generator gives
  identical output under `PYTHONHASHSEED` 0, 1 and 2 (F2).

## Out of scope / follow-ups (proposed issues, not done here)

- Move `_GENERIC_NON_TECH_TOKENS`, `_DOMAIN_FAMILY_SYNONYMS` (`llm_corroboration.py`) and
  `_TECHNICAL_CONTEXT_CUES` (`extractor.py`) to config (Q1).
- The strategy manifest (`src/decisions/strategy.py:64-90`) does not hash `config/presets/`, so an
  edit to the word list does not change `strategy_version` (Q6).
- `load_presets` globs `presets/*.yaml`, so a `presets/it.local.yaml` would load as an extra preset.
  Decide whether local overrides of presets are supported.
- The comment at `principal_skill.py:161-163` says platform tools are "acceptable as principal
  skills". The list never took part in gating; it only fed the known-technology set. Fixing the
  wording becomes moot here because the list moves, but the it.yaml comment must describe the real
  role.
- Per-line-of-work skill tags in the normalize fallback (already an owner-decided separate issue).
- IT words elsewhere in `src/`, outside the AC3 scan scope (F4):
  - `src/esco/loader.py:43-150` seed terms (typescript, java, c#, go, rust, php…);
  - `src/pipeline/scoring.py:183-184` (`"js": ["javascript"]`, `"ts": ["typescript"]`) and `:324`
    (`_STRICT_BOUNDARY_DOMAIN_TERMS = {"rust"}`);
  - `src/pipeline/filter.py:60-61` (the same alias map);
  - `src/ai/prompt.py` examples (owner: mixed by design; listed for completeness).
- Pre-existing nondeterminism (F2): `_extract_skill_importance` (`extractor.py:347-445`) iterates a
  set of variants. For a language with several variants at different positions (Golang/go), Signal
  3, Signal 4 and the snippet depend on `PYTHONHASHSEED`, so the same offer can be a penalty under
  one seed and a hard reject under another. Proposed fix: iterate positions in text order. That is a
  behaviour change, so it gets its own issue.
- Test comments mentioning `_CORE_LANGUAGES` (`test_hard_filter_profile_adaptability.py:224-236`,
  `test_requirements_gate_llm_upgrade.py:361`) are left as they are, because tests stay unmodified;
  this is docs drift to fix later.

## Commit split

1. `test(requirements): pin technology word-list results before the move`: the equivalence test,
   the golden fixture and its generator `scripts/build_technology_vocabulary_golden.py`. Green on
   unchanged code. The body lists any corpus case excluded by the seed check (F2), or says "none".
2. `refactor(requirements): read the technology word list from the IT preset`:
   - files: `config/presets/it.yaml`, `src/requirements/vocabulary.py`, `principal_skill.py`,
     `extractor.py`, `llm_corroboration.py`, `src/discovery/presets.py`, `orchestrator.py`,
     `evaluation/runner.py`, and the new tests in `tests/test_preset_vocabulary.py`;
   - body: `Refs #266`, and the statement "no decision change: equivalence test unmodified".
3. `docs(adr): record the technology word list in the IT preset`: ADR 0029, `docs/architecture.md`
   (F9) and this plan file. Body: `Closes #266`.

## Red Team verdict — round 1 (plan)

VERDICT: REQUEST_CHANGES
MODE: plan
ISSUE: #266 — REQUEST_CHANGES
ROUND: 1
PLAN_SHA256: d7156489e94ce1cf1ea50561830dec654858895d2178a25797d4b4ce7074125f (same as sent)
REVIEWED_SHA: 8985d0f1040cbe0f8314a05146f5384234ad7461. origin/main is now at ac8fbbc. That commit only adds AUTOMATION_LOG.md lines recording the owner answers, so it does not conflict with this plan.

Setup checks: the remote is `ItackFPS/Find-Your-Job-With-AI-Public`. `import src` resolves inside the worktree. The only untracked file is the plan. I read only the plan file and the inputs listed above. Nothing else was handed to me.

## What I understood
**Problem:** The requirements gate rejects or penalises IT offers whose title or description names a technology the candidate lacks. Its word list is hard-coded in `src/requirements/principal_skill.py:70-291`: languages, families, platforms, framework→language links, role words, aliases, and the R and .NET rules. Since #266 the list only acts for profiles whose preset sets `technology_gate`, but it is still code. Users cannot see it, other trades cannot have their own list, and #266 AC2/AC3 are unmet.

**Plan:**
1. Commit 1 adds a characterization golden test on unchanged code.
2. Commit 2 does four things:
   - copies the tables verbatim into `it.yaml` under `requirements.technologies`;
   - adds `vocabulary.py`, a frozen dataclass that precomputes the known set, the free-text patterns and the role, R and .NET regexes;
   - loads the list per preset in `presets.py`, with an app-wide merged fallback and a warning;
   - threads an optional `vocabulary=` argument through `principal_skill`, `extractor`, `llm_corroboration`, the orchestrator and the runner, and adds the AC3 AST-scan test and loader tests.
3. Commit 3 updates ADR 0029 and closes #266.

## Findings
- **F1** · kind: bug · severity: medium · issue: #266 · where: Proposed solution §2 (regex precompute), §3.
  - **Problem:** an empty word list produces a regex that matches everywhere. This happens when a preset has `languages` but no `title_role_words`, or a role-adjacent/attached-suffix entry with empty `role_words`.
  - **Evidence:**
    - `re.search(r'\b(?:)\b','Responsable logistique java')` gives a match at 0, so every title "has a role" and any language word in it rejects.
    - `re.search(r'\b(?:)\s+r\b(?!&)','Analyste r confirme')` gives `' r'`.
    - `re.search(r'(?:)\.net\b(?![a-z0-9.])','commercial planet.net')` gives `'.net'`, which is exactly the false positive `principal_skill.py:323-327` exists to prevent.
  - The shipped data is not affected. Custom or merged presets are, and the plan explicitly supports them (`test_a_preset_word_list_replaces_the_apps_list`).
  - **Fix (paste into §2):** "A pattern is built only from non-empty word lists. If `title_role_words` is empty, there is no role regex and `has_role` is always False. A role-adjacent language contributes its role patterns only if `role_words` is non-empty, and its slash patterns only for its non-empty `slash_partners`. An attached-suffix language with empty `role_words` contributes no pattern. Every word in every pattern (role words, TOK, partners, suffix) goes through `re.escape`." Add test `test_empty_role_word_lists_match_nothing`: a vocabulary with `languages: {java: [java]}` and no role words; "Responsable logistique java" yields `[]`, and "planet.net" with an empty attached-suffix role list yields no `.net`. On a naive implementation this fails with `['java']`.

- **F2** · kind: completion · severity: medium · issue: #266 · where: "Tests to add" commit 1, Regression risk 1.
  - **Problem:** the description path today depends on set iteration order, which changes with the hash seed. So "identical results" has no single "today" for some inputs.
  - In `extractor.py:347-445`, `positions`/`mandatory_pos` follow `for variant in variants`, which iterates a set. Signal 3 (`break` on the first window with a centrality phrase), Signal 4 (first window with years) and `raw_snippet = mandatory_pos[0]` therefore depend on that order.
  - **Reproduced:** scratch script `/tmp/claude-0/-home-user-Find-Your-Job-With-AI-Public/55aef51b-7fd4-55b9-8792-9c7376ece459/scratchpad/rt/order.py`. The description has "principalement en Golang, obligatoire, 3 ans" and, far apart, "principalement en go, requis avec 6 ans". With `PYTHONHASHSEED` 0, 1 and 3 the result is `('go','mandatory',False)`. With 2, 4 and 5 it is `('go','mandatory',True)`. That is the difference between a 40% penalty and a hard reject.
  - The plan's frozenset keeps this behaviour (still random). An implementer who stores variants as ordered tuples "for determinism" changes it silently.
  - The planned corpus is stable: `/tmp/claude-0/-home-user-Find-Your-Job-With-AI-Public/55aef51b-7fd4-55b9-8792-9c7376ece459/scratchpad/rt/corpus.py`, 122 jobs × 7 skill sets, gives the same md5 under 10 seeds.
  - **Fix (paste):** "Variants stay unordered sets (`frozenset`): do not iterate them in YAML order. This preserves today's behaviour, including a pre-existing dependence of `_extract_skill_importance` on set order when one language has several variants at different positions. That dependence is reported as a separate proposed issue, not fixed here. The golden generator is run under PYTHONHASHSEED=0, 1 and 2 and must produce identical output. A case that differs between seeds is removed from the corpus and listed in the commit body." Add the order dependence to "Out of scope / follow-ups".

- **F3** · kind: question · severity: medium · for: plan author · issue: #266 · where: Tests commit 1 ("no regeneration switch", "reviewer … regenerate it").
  - **Lifetime and maintenance of the golden are unstated.** After the move, the list is editable config. The golden reads the shipped `config/presets/it.yaml` through `app_technology_vocabulary()`. So any intentional, owner-approved word-list edit, or a user editing their local copy, fails this test, and the repo offers no way to regenerate it.
  - Also, "the reviewer regenerates it on the parent of commit 2" needs the generator. It is a scratch script that is not committed, so a later reviewer cannot run it.
  - **Fix:** state one of the following:
    - (a) The test stays permanently. Its generator is committed, e.g. `tests/fixtures/technology_vocabulary/README.md` with the exact command, or a script under `scripts/`. The docstring says "regenerate only with owner approval of a word-list change".
    - (b) The test is temporary. It is removed in a named later commit once the G-MO-T and benchmark pins are deemed enough.
  - Also state that "green on the commit-1 tree" is itself the proof the fixture matches the old code, so the regeneration check is optional.

- **F4** · kind: completion · severity: medium · issue: #266 · where: Acceptance criteria, Out of scope.
  - **Problem:** #266 AC3 reads "A test fails on profession-specific vocabulary in `src/`", but the AC3 test scans only `src/requirements/*.py`. IT vocabulary stays elsewhere in `src/`. An AST scan of `src/` outside requirements, with the same tokens, found:
    - `src/esco/loader.py:43-150` (seed terms such as typescript, java, c#, go, rust, php; 293 hits);
    - `src/pipeline/scoring.py:183-184` (`"js": ["javascript"]`, `"ts": ["typescript"]`) and `:324` (`_STRICT_BOUNDARY_DOMAIN_TERMS = {"rust"}`);
    - `src/pipeline/filter.py:60-61` (the same alias map);
    - `src/ai/prompt.py` (owner-decided mixed examples).
  - The owner approved closing #266 and keeping the small lists in code (ac8fbbc). The plan never says the AC3 test is limited to `src/requirements` or that these other lists remain, so a newcomer cannot tell whether "Closes #266" is justified.
  - **Fix (paste into Acceptance criteria):** "AC3 is met for the requirements gate: the test scans `src/requirements/*.py` (orchestrator Q5). IT words remaining elsewhere in `src/` are out of scope and listed as follow-ups: `src/esco/loader.py` seed terms, `src/pipeline/scoring.py:183-184,324`, `src/pipeline/filter.py:60-61`, and the `src/ai/prompt.py` examples (owner: mixed by design)." Add the same items to "Out of scope". If the orchestrator judges the owner's "close" answer was given without this list, ask the owner again.

- **F5** · kind: completion · severity: low · where: Tests commit 1 corpus.
  - "6 × 72 G-MO-T + 50 synthetic = 482 jobs" overstates the corpus. `md5sum` shows all six G-MO-T `jobs.jsonl` files are identical (`345156148422701a926a15145a6b6f7b`), so there are 122 distinct jobs.
  - **Fix:** "122 distinct jobs (the six G-MO-T files share one jobs.jsonl); each G-MO-T profile's skills are run over it". Glob the datasets in sorted order so case indices are stable.

- **F6** · kind: completion · severity: low · where: §4 steps 3-4, §2 merge.
  - Not specified: which variants are used for a framework-implied language, or for an attached-suffix language that is missing from `languages`.
  - **Fix:** "variants = `languages[lang]` when present, else `{lang}`". Also: "`merge`: for `framework_languages`, the first-seen mapping wins; role-adjacent and attached-suffix role words are unioned."

- **F7** · kind: completion · severity: low · where: §5.
  - Give the exhaustive list of extractor call sites that must receive `self._vocab`:
    - `extractor.py:250` (`_normalize_user_skills`);
    - `:251-256` (effective languages);
    - `:294` (detect);
    - **`:536`** (`user_norm = _normalize_user_skills(self._user_skills)`; easy to miss);
    - `:601` and `:669` (`evaluate_llm_tech_claim`).
  - Missing one falls back silently to the app list. That is identical for the shipped config but inconsistent for custom presets.

- **F8** · kind: completion · severity: low · where: AC3 test.
  - `llm_corroboration._GENERIC_NON_TECH_TOKENS` is an annotated assignment (`ast.AnnAssign`, `llm_corroboration.py:44`), so the exclusion must handle both `Assign` and `AnnAssign`.
  - State why role words and aliases are not scanned: they occur legitimately at `career_level.py:93` (`'lead'`) and `education.py:52` (`'ingenieur'`).
  - The tokens include common words (next, rest, play, echo, express, spring, shell). The failure message should give file:line and the token, and say "move it to the preset or add the top-level name to the exclusion list with a reason".

- **F9** · kind: completion · severity: low · where: commit 3 docs. `docs/architecture.md:129` names `KNOWN_TECHNOLOGIES`; update it together with ADR 0029. The `principal_skill.py:42` comment mentions `_CORE_LANGUAGES`; update or delete it in commit 2.

- **F10** · kind: completion · severity: low · where: it.yaml header. Document that role-adjacent tokens are matched with `\b` and so must be word characters (a `c#` entry would not work there), and that `free_text_excluded` affects only normalization tagging.

- **F11** · kind: completion · severity: low · where: commit-1 assertion 4. Use the aliases (`js`, `ts`, `node`, `nodejs`, `vuejs`, `csharp`, `dotnet`) and a few role words as negative probes. Today they are not known technologies (`_build_known_technologies` excludes aliases), so this catches aliases leaking into `known_technologies`.

- **F12** · kind: completion · severity: low · where: §2/§3 warning text. `parse_technologies` returns None when `languages` is empty, so the warning "has no requirements.technologies" is misleading for a block that has families but no languages. Use "has no usable requirements.technologies.languages".

## Questions I answered myself
- **Does the plan's YAML block equal the code tables?** Yes. Scratch script `/tmp/claude-0/-home-user-Find-Your-Job-With-AI-Public/55aef51b-7fd4-55b9-8792-9c7376ece459/scratchpad/rt/yamlcheck.py`:
  - languages and families are equal, same key order, with no duplicate members;
  - platforms and free_text sets are equal;
  - every parsed value is `str` (no YAML 1.1 boolean or number surprises);
  - the role-word regex equals `_TITLE_ROLE_WORDS` on 40 probes;
  - the .NET suffix list equals `_NET_COMPOUND_TITLE_PATTERN` on 160 probes.
  The plan already states this.
- **Are the 4 generated R patterns equivalent to the 6 old ones?** Yes. `/tmp/claude-0/-home-user-Find-Your-Job-With-AI-Public/55aef51b-7fd4-55b9-8792-9c7376ece459/scratchpad/rt/rcheck.py` compares them over all 1-3 token combinations of 19 parts, joined by space or nothing: 0 differences.
- **Are the AC3 exclusion targets top-level names?** Yes: `extractor.py:157`, `:809` and `llm_corroboration.py:44`. Note the AnnAssign in F8.
- **Import cycle?** Importing `src.discovery.presets` and then `principal_skill` works. `src/requirements/__init__` imports only gate and models. The lazy imports at call time are safe.
- **Is `KNOWN_TECHNOLOGIES` imported anywhere?** No, only docstrings mention it, plus `docs/architecture.md:129` (F9).
- **Is DEFAULT_CONFIG_DIR independent of the working directory?** Yes: `presets.py:29` is `Path(__file__).resolve().parents[2] / "config"`.
- **Do upgrades or the strategy manifest touch presets?** No: grep of `src/upgrade` and `src/decisions/strategy.py` finds nothing (Q6 follow-up as stated).

## Checklist
0. **Could a newcomer follow it?** Mostly. F3 is open, and F1/F6 leave guessing for custom data.
1. **Problem understood?** Yes. It matches my restatement and the AUTOMATION_LOG entry in ac8fbbc.
2. **Root cause backed by code?** Yes. `principal_skill.py:70-291` and `extractor.py:61,253` match the plan's table. I verified the line numbers.
3. **Fixes the cause, not a symptom?** Yes: the data moves to config and the code keeps the algorithm.
4. **Simpler option?** A single module-level vocabulary loaded from it.yaml, with no per-profile vocabulary, would be simpler. But AC2 asks for "applies only to matching profiles", so the per-preset design is justified.
5. **Regressions; callers checked:**
   - `normalize.py:17`, `api/routes/jobs.py:25,117`, `skills.py:38`, `skillgraph/graph.py:28,57`;
   - `orchestrator.py:866-873`, `runner.py:145,176`;
   - `extractor_agreement.py:53`;
   - the scripts under `scripts/` and about 80 test constructors of `RequirementExtractor(user_skills=…)`.
   All of them keep their two-argument or default call forms. The risks are F1 (custom data) and F2 (order).
6. **Contracts:** `DiscoveryPreset` gets an additive field. Nothing compares or hashes it (grep). `KNOWN_TECHNOLOGIES` is removed and has no importers. No DB, API or payload change.
7. **Security:** YAML `safe_load` (`presets.py:97`). Words must be `re.escape`d everywhere (F1). Literal alternations carry no ReDoS risk. Lab data is not involved.
8. **Edge cases:**
   - Empty lists: F1.
   - Order and hash seed: F2.
   - The `"c#"` quoting is noted in the plan.
   - CRLF is irrelevant to JSON and YAML parsing.
   - A malformed block gets the fallback and a warning, which is tolerant.
9. **Migration:** older preset copies without the list fall back to the app list with a warning (owner Q2). No DB change.
10. **Tests:** strong overall. The commit-1 golden, the G-MO-T tests and the benchmark pin the result, and the baseline of 6 targeted files ran 223 passed in 2.89s. Gaps: F1 test, F2 seed check, F3 lifetime, F8 and F11.
11. **Stage boundaries:** vocabulary loading stays in discovery/presets and matching stays in requirements. Consistent with the existing `technology_gate_applies` pattern.
12. **Scope:** about 8 files and about 400 lines, at the §11.8 threshold, and the plan states it. The new support for per-preset custom lists is feature-like but is required by AC2.
13. **Other issues:** no recent commits on origin/main touch these files (`git log`). The owner-decided follow-ups (normalize skill tags, smaller lists) are separate.
14. **Hides problems?** No test is weakened and existing tests stay unmodified. But F2's pre-existing non-determinism must be reported, not left implicit.

## What I tried that did not break it
- Equality of the YAML block with the tables, including key order (the reason order depends on it).
- An exhaustive comparison of the R patterns.
- Equivalence of the role-word and .NET-suffix regexes on near-miss words.
- Seed stability of the planned corpus under 10 seeds.
- Import cycles with the lazy import.
- AST exclusion targets are top-level.
- Callers of `is_skill_label` and `extract_known_technologies` keep working with the app-vocabulary default.
- Presets-folder fallback for strategy bundles (`presets.py:222-223`).

## Coverage
- `src/requirements/principal_skill.py` (whole file).
- `src/requirements/extractor.py:55-70, 205-500, 530-680, 805-815`.
- `src/requirements/llm_corroboration.py` (imports, :40-50, :213-243).
- `src/requirements/__init__.py`.
- `src/discovery/presets.py` (whole file).
- `config/presets/it.yaml` (whole file).
- `src/pipeline/orchestrator.py:855-880`, `src/evaluation/runner.py:140-180`.
- `src/api/routes/jobs.py`, `skills.py`, `src/skillgraph/graph.py` (usage lines).
- `tests/test_preset_vocabulary.py:1-40`.
- The G-MO-T datasets (md5 and profiles).
- `docs/adr/0029…`, `docs/architecture.md:129`.
- `docs/automation/plans/integration-2026-12-02.md` (#266 sections).
- Issue #266 (body; no comments).
- `git show ac8fbbc`.
- Scratch scripts in `/tmp/claude-0/-home-user-Find-Your-Job-With-AI-Public/55aef51b-7fd4-55b9-8792-9c7376ece459/scratchpad/rt/`: `scan_all.py`, `scan_req.py`, `yamlcheck.py`, `rcheck.py`, `order.py`, `corpus.py`.

## Residual risks / not verified
- I did not regenerate a full golden; the plan's ~40 edge titles do not exist yet.
- I did not run the full `not network` suite (plan mode).
- Performance of per-call `merge` in `technology_vocabulary` is not measured; it is expected to be negligible, once per run.
- Behaviour of user presets that live outside `DEFAULT_CONFIG_DIR` but share its name was not tested.

## Dispositions — round 1

F1: accepted — fixed in Proposed solution §2 ("Empty lists never produce a pattern"), Tests (`test_empty_role_word_lists_match_nothing`), Acceptance criteria
F2: accepted — fixed in Proposed solution §2 ("Variants stay unordered sets"), Tests commit 1 (seed check under PYTHONHASHSEED 0/1/2), Regression risks 1, Acceptance criteria, Out of scope (pre-existing nondeterminism follow-up)
F3: accepted — fixed in Tests commit 1 ("Generator and lifetime": permanent test, committed generator `scripts/build_technology_vocabulary_golden.py` with exact command, docstring rule, commit-1 green is the proof), Files table, Commit split
F4: accepted — fixed in Acceptance criteria (AC3 scope statement as proposed; owner answers stand per orchestrator) and Out of scope (esco/loader, scoring.py, filter.py, prompt.py)
F5: accepted — fixed in Tests commit 1 corpus (122 distinct jobs, sorted glob) and Regression risks 1
F6: accepted — fixed in Proposed solution §4 (variants = `languages[lang]` else `{lang}`) and §2 merge rules (framework first-seen wins, role words/partners unioned)
F7: accepted — fixed in Proposed solution §5 (exhaustive call-site table incl. `extractor.py:536`, grep check)
F8: accepted — fixed in Tests commit 2 AC3 test (Assign + AnnAssign, why role words/aliases are not scanned, failure message)
F9: accepted — fixed in Required changes (commit 2 comment at `principal_skill.py:40-44`; commit 3 `docs/architecture.md:129`), Files table, Commit split
F10: accepted — fixed in Required changes (it.yaml header notes on `\b`-matched role-adjacent tokens and on `free_text_excluded`)
F11: accepted — fixed in Tests commit 1 assertion 4 (alias and role-word negative probes)
F12: accepted — fixed in Proposed solution §3 (warning text "has no usable requirements.technologies.languages")

## Red Team verdict — round 2 (plan)

VERDICT: REQUEST_CHANGES
MODE: plan
ISSUE: #266 — REQUEST_CHANGES (one new medium finding, F13, and it is my own error from round 1; everything else is resolved)
ROUND: 2
PLAN_SHA256: 8551bb76882b510b4da29497a36a2ce68e32cdbcb18d3efe109fa5c3539551bd (same as sent)
REVIEWED_SHA: 8985d0f1040cbe0f8314a05146f5384234ad7461. origin/main is at ac8fbbc, which only changes AUTOMATION_LOG.md, so it does not conflict.

## What I understood
**Problem:** unchanged from round 1. The requirements gate's IT word list is hard-coded in `src/requirements/principal_skill.py`. Since #266 it acts only for presets with `technology_gate`, but it is still code, so #266 AC2 and AC3 are unmet.

**Plan:**
1. **Commit 1** pins today's results with a golden over 122 distinct jobs and about 40 edge titles. It also commits the generator `scripts/build_technology_vocabulary_golden.py`, which must give the same output under hash seeds 0, 1 and 2.
2. **Commit 2:**
   - moves the tables verbatim into `config/presets/it.yaml` under `requirements.technologies`;
   - adds `src/requirements/vocabulary.py` (dataclass, parser, merge, precomputed patterns; empty lists build no pattern; variants stay frozensets);
   - adds per-preset loading in `presets.py`, falling back to the app's own presets with a warning;
   - threads the vocabulary through all listed call sites;
   - adds the AC3 AST-scan test and the loader tests.
3. **Commit 3** updates ADR 0029 and `docs/architecture.md`, adds the plan file, and closes #266.

## Earlier findings
- **F1: resolved.** §2 "Empty lists never produce a pattern" (plan lines 275-284) covers the role regex, the role-adjacent patterns, the attached-suffix pattern, `re.escape` on every word, and dropping empty strings. The test `test_empty_role_word_lists_match_nothing` (lines 533-539) covers my three reproduced cases. Without the rule, `\b(?:)\b` makes every title "have a role", so the first assertion would get `['java']` instead of `[]`.
- **F2: resolved.** Lines 285-295 keep variants as frozensets with keys in order. Lines 478-481 add the seed check. The pre-existing order dependence is listed in Out of scope (lines 627-631).
- **F3: resolved.** Option (a): the test is permanent and the generator is committed with an exact command (lines 469-490). The rule "regenerate only with an owner-approved word-list change" is stated, and "green on commit 1 is the proof".
- **F4: resolved.** The AC3 scope statement is at lines 599-604 and the remaining IT words are in Out of scope (lines 621-626). The orchestrator's note that the owner's answers stand is accepted; I am not reopening it.
- **F5: resolved.** Lines 437-441 and 570: 122 distinct jobs, sorted glob.
- **F6: resolved.** Variants for framework, role-adjacent and suffix languages are defined at lines 350-352. Merge rules are at lines 302-306.
- **F7: resolved.** The call-site table plus a grep check are at lines 375-389.
- **F8: resolved.** Lines 511-518 add AnnAssign handling, the reason role words and aliases are skipped, and the failure message.
- **F9: resolved.** Lines 420-428 and the Files table.
- **F10: resolved.** Lines 421-424.
- **F11: resolved as written, but my own round-1 claim behind it was partly wrong.** See F13.
- **F12: resolved.** Line 324.

## Findings
- **F13** · kind: bug · severity: medium · issue: #266 · where: Tests, commit 1, assertion 4 (plan lines 461-465).
  - **Problem:** assertion 4 requires `is_skill_label(..., technologies_only=True)` to be False for the aliases `ts`, `vuejs`, `csharp` and `dotnet`. On unchanged code all four are already known technologies. So commit 1 would fail on the very tree it is supposed to pin.
  - **Why they are known today:** `ts` and `vuejs` are members of the javascript family (`principal_skill.py:115,121`). `csharp` and `dotnet` are variants of the c# and .net languages (`:83-84`).
  - **Evidence** (run with the scratchpad venv on 8985d0f):

    ```
    python -c "from src.requirements.principal_skill import KNOWN_TECHNOLOGIES as K; ..."
    js False · ts True · node False · nodejs False · vuejs True · csharp True · dotnet True · developpeur False · engineer False · lead False
    ```

  - This came from my round-1 F11 text ("today `_build_known_technologies` excludes aliases"). That is true only for aliases that appear nowhere else in the tables.
  - **Fix (replace the probe sentence in assertion 4):** "The negative probes are 20 non-technology words, the aliases that appear only in `skill_aliases` (`js`, `node`, `nodejs`), and the role words `developpeur`, `engineer`, `lead`. All of these give False on 8985d0f. The aliases `ts`, `vuejs`, `csharp` and `dotnet` are also family members or language variants, so they are known technologies today and belong to the saved positive list."

## Questions I answered myself
- **Does "empty strings are dropped while parsing" match the existing helper?** Yes. `_str_list` at `presets.py:37-40` already drops values that are empty after `strip()`.
- **Does the F1 test's first case depend on the role regex alone?** Yes. With no `title_role_words`, `has_role` is False, so the language loop is skipped and no framework applies. The result is `[]`, which is right.
- **Are the round-1 results still valid?** Yes. The YAML equivalence (`yamlcheck.py`), the R pattern equivalence (`rcheck.py`) and the corpus seed stability (`corpus.py`, 10 seeds) are unchanged: the YAML block and the regex rules in the plan are unchanged.

## Checklist
0. **Could a newcomer follow the plan?** Yes, except for the probe list in F13.
1. **Is the problem correctly understood?** Yes; it matches my restatement and the ac8fbbc log.
2. **Is the root cause backed by code?** Yes; verified in round 1 (`principal_skill.py:70-291`, `extractor.py:61,253`).
3. **Does the change fix the cause?** Yes; the data moves to config and the code keeps only the matching algorithm.
4. **Is there a simpler option?** A single global list loaded from it.yaml would be simpler, but AC2 requires "applies only to matching profiles", so the per-preset design is justified.
5. **Regressions; which callers were checked?** The same callers as round 1. All keep their default call forms, and the call-site table (F7) closes the gaps for custom vocabularies.
6. **Contracts:** one additive `DiscoveryPreset` field. `KNOWN_TECHNOLOGIES` is removed and nothing imports it. No DB, API or payload change.
7. **Security:** YAML is read with `safe_load`, every word is escaped (F1), and literal alternations carry no ReDoS risk.
8. **Edge cases:**
   - empty lists (F1) and hash-seed order (F2) are now covered;
   - a missing or malformed block falls back to the app list with a warning.
9. **Migration:** an older preset copy without the list falls back to the app list with a warning (owner Q2).
10. **Tests:** sufficient once F13 is fixed. The baseline of 6 targeted files passed 223 in round 1.
11. **Stage boundaries:** loading stays in discovery/presets and matching stays in requirements.
12. **Scope:** about 9 files and about 400 lines, at the CLAUDE.md §11.8 threshold, and the plan says so up front.
13. **Other issues:** nothing on origin/main touches these files. The follow-ups are listed.
14. **Does it hide a problem?** No. The non-determinism is reported as a follow-up, not hidden, and no test is weakened.

## What I tried that did not break it
- Checked every F1 test case against the new rules by reasoning.
- Checked that `_str_list` already drops empty strings.
- Checked that the generator's entry points survive the move (assertions 1-5 call the same public call forms on both trees).
- Checked that the AC3 exclusions (Assign and AnnAssign) match the real top-level names at `extractor.py:157`, `extractor.py:809` and `llm_corroboration.py:44`.

## Coverage
- Plan lines 255-826 (§2-§5, Files, Required changes, Tests, Migration, Risks, Acceptance criteria, Out of scope, Commit split, Dispositions).
- `principal_skill.py:70-197` (for F13).
- `presets.py:37-40`.
- The round-1 scratch scripts in `/tmp/claude-0/-home-user-Find-Your-Job-With-AI-Public/55aef51b-7fd4-55b9-8792-9c7376ece459/scratchpad/rt/`.

## Residual risks / not verified
- The golden and its about 40 edge titles do not exist yet; they will be checked in implementation mode.
- The full `not network` suite was not run (plan mode).

## Dispositions — round 2

F13: accepted — fixed in Tests commit 1 assertion 4 (negative probes limited to skill-only aliases `js`, `node`, `nodejs` plus role words; `ts`, `vuejs`, `csharp`, `dotnet` moved to the positive list; verified on 8985d0f: js/node/nodejs/developpeur/engineer/lead False, ts/vuejs/csharp/dotnet True)

## Red Team verdict — round 3 (plan)

VERDICT: APPROVE
MODE: plan
ISSUE: #266 — APPROVE
ROUND: 3
PLAN_SHA256: 77b75ba2e8c5c30dff91405519aa77bef8b3f76606a5deb9d485cd378f37f925 (matches the hash you sent)
REVIEWED_SHA: 8985d0f1040cbe0f8314a05146f5384234ad7461. origin/main is at ac8fbbc, which only changes AUTOMATION_LOG.md, so it does not conflict.

## What I understood
**Problem:** The requirements gate's IT word list is hard-coded in `src/requirements/principal_skill.py`. It covers:
- languages and their spelling variants;
- language families;
- platform tools;
- framework→language links;
- title role words;
- skill aliases;
- the special rules for "R" and ".NET".

Since #266 the list only rejects offers for profiles whose preset sets `technology_gate`, but it is still code. Users cannot see or change it, other trades cannot carry their own list, and #266 AC2 and AC3 are unmet.

**Plan:**
1. **Commit 1** pins today's results with a golden test and commits its generator, `scripts/build_technology_vocabulary_golden.py`. The corpus is 122 distinct jobs plus about 40 edge titles. The generator must give the same output under hash seeds 0, 1 and 2.
2. **Commit 2:**
   - moves the tables verbatim into `config/presets/it.yaml`;
   - adds `src/requirements/vocabulary.py`; empty word lists build no pattern, and variants stay unordered sets;
   - loads the list per preset; a gate preset without a list falls back to the app's own list with a warning;
   - passes the list through every call site in the plan's table;
   - adds the AC3 scan test and the loader tests.
3. **Commit 3** updates ADR 0029 and `docs/architecture.md`, adds the plan file, and closes #266.

## Earlier findings
- F1–F12: resolved in round 2. No new evidence, so I am not reopening them.
- **F13: resolved.** Assertion 4 (plan lines 461-472) now uses only `js`, `node`, `nodejs`, `developpeur`, `engineer` and `lead` as negative probes. It moves `ts`, `vuejs`, `csharp` and `dotnet` to the positive list and cites `principal_skill.py:83-84,115,121`. This matches what I measured on 8985d0f: js, node, nodejs and the three role words are False; ts, vuejs, csharp and dotnet are True. The test is now consistent with the unchanged tree it pins.

## Findings
None open.

## Questions I answered myself
- **Is the corrected probe list consistent with today's code?** Yes. Checked against `KNOWN_TECHNOLOGIES` on 8985d0f (round-2 command), and the author re-checked it with `is_skill_label`.
- **Did anything else change since round 2?** The only change in the plan body is assertion 4, plus the new dispositions section. The sections I verified in rounds 1-2 are untouched.

## Checklist
0. **Can a newcomer follow it without guessing?** Yes. Every step names its files, functions, data and checks, and no question is open.
1. **Is the problem understood correctly?** Yes. It matches my restatement and the owner log in ac8fbbc.
2. **Is the root cause backed by code?** Yes: `principal_skill.py:70-291` and `extractor.py:61,253`.
3. **Does it fix the cause, not a symptom?** Yes. The data moves to config and the code keeps only the matching algorithm.
4. **Is there a simpler option?** A single global list loaded from `it.yaml` would be simpler, but AC2 requires the list to apply only to matching profiles.
5. **Regressions; which callers were checked?**
   - `normalize.py`, `api/routes/jobs.py`, `skills.py`, `skillgraph/graph.py`
   - `orchestrator.py`, `runner.py`, `extractor_agreement.py`
   - the scripts that build a `RequirementExtractor`, and about 80 test constructors

   All keep working through the optional `vocabulary=` argument.
6. **Contracts:** `DiscoveryPreset` gains one field and `KNOWN_TECHNOLOGIES` is removed; nothing imports it. No DB, API or payload change.
7. **Security:** the YAML is read with `safe_load`, every word is passed through `re.escape`, and no lab data is involved.
8. **Edge cases:**
   - Empty lists build no pattern (F1).
   - Hash-seed order is kept as today and checked by the seed run (F2).
   - The correct variant set is used for implied languages (F6).
   - A malformed block falls back with a warning.
9. **Migration:** a gate preset without a list falls back to the app's list with a warning (owner answer Q2).
10. **Tests:** the golden test with corrected probes, the AC3 scan, the loader tests, the empty-list test, the seed check and the G-MO-T and benchmark tests are enough. Baseline: 223 passed in round 1.
11. **Stage boundaries:** loading stays in `src/discovery/presets.py` and matching stays in `src/requirements`.
12. **Scope:** about 9 files and about 400 changed lines, which is at the CLAUDE.md §11.8 threshold. The plan states this up front.
13. **Other issues:** nothing on origin/main collides. Follow-ups are listed, including the remaining IT words elsewhere in `src/` and the existing order dependence.
14. **Does it hide a problem?** No test is weakened. The existing hash-seed nondeterminism is reported as a follow-up rather than hidden.

## What I tried that did not break it
- Compared the YAML block with the code tables, including key order.
- Compared the old and new R patterns over all 1-3 token combinations of 19 parts: no difference.
- Compared the role-word and .NET regexes on near-miss words: no difference.
- Ran the corpus under 10 hash seeds: identical results.
- Checked the lazy import for an import cycle: none.
- Confirmed the AC3 exclusion targets are top-level names (including the annotated one).
- Checked the empty-list rules against the regexes that match everything when a list is empty.
- Checked the corrected probe list against today's known-technology set.

## Coverage
- The plan as a whole (rounds 1-3), focusing on assertion 4 (lines 455-475) and the round-2 dispositions.
- Code read in earlier rounds:
  - `src/requirements/principal_skill.py`
  - `src/requirements/extractor.py` (relevant ranges)
  - `src/requirements/llm_corroboration.py`
  - `src/discovery/presets.py`
  - `config/presets/it.yaml`
  - the orchestrator and runner call sites
  - the API and skill-graph callers
  - the G-MO-T datasets
  - `docs/adr/0029…` and `docs/architecture.md:129`
- Scratch scripts in `/tmp/claude-0/-home-user-Find-Your-Job-With-AI-Public/55aef51b-7fd4-55b9-8792-9c7376ece459/scratchpad/rt/`.

## Residual risks / not verified
- The golden file and the about 40 edge titles do not exist yet; they get verified in implementation mode.
- The full `not network` suite has not been run yet (plan mode).
- The implementation-mode review should check:
  - that the equivalence test is byte-identical between commits 1 and 2;
  - that the seed-check output is identical under seeds 0, 1 and 2;
  - that the grep from the plan's §5 shows a `vocabulary` argument on every call site.

Orchestrator: plan approved at sha256 77b75ba2e8c5c30dff91405519aa77bef8b3f76606a5deb9d485cd378f37f925 (content above this verdict section; the appended review log does not change the plan).
