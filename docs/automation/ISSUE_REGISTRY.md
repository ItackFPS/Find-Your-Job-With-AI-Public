# Issue registry

Every open issue of `ItackFPS/Find-Your-Job-With-AI-Public` has a row (owner condition C3).
Maintained by the `/issue-run` orchestrator only; refreshed against GitHub at session start,
after every merge and at session end. Statuses and lifecycle: [`README.md`](README.md).

Last refresh: 2026-12-01 — open issues on GitHub: 48, rows below: 48.

Classification and priority are preliminary (from labels and the `[P0]`–`[P3]` title prefix)
until an issue is investigated. "CI" is the last known check result of the linked PR.

## Open issues

| Issue | Title | Class | Prio | Status | Agent | Branch | Plan | Red Team | PR | CI | Merge commit | Updated |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| [#258](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/258) | Validate and reactivate the first collectors (official sources first) | Validation | P0 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#259](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/259) | Decide which job sources a public release ships | Decision | P1 | Red Team review (existing PR, C2) | orchestrator | `docs/259-job-sources-adr` | — | pending | [#331](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/331) | green | — | 2026-12-01 |
| [#260](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/260) | Choose a decision-journal retention that bounds database growth | Bug | P1 | Awaiting user decision: final APPROVE at 219e2cf, CI green; merge held on #260 Q2 (fresh-install backup copy) | orchestrator | `fix/260-decision-journal-retention` | — | R1 REQUEST_CHANGES, R2 APPROVE | [#332](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/332) | green | — | 2026-12-01 |
| [#261](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/261) | Validate non-IT job recall end to end | Validation | P1 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#262](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/262) | Full end-to-end validation on a clean Windows account or VM | Enhancement | P1 | Blocked (owner action): needs a clean Windows account/VM | — | — | — | — | — | — | — | 2026-12-01 |
| [#263](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/263) | 2.0 release checklist | Enhancement | P1 | Blocked (owner action): release publication checklist | — | — | — | — | — | — | — | 2026-12-01 |
| [#264](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/264) | Labelling: auditor-sample spot-check and real-v3 labels | Decision | P1 | Blocked (owner action): labelling by the owner | — | — | — | — | — | — | — | 2026-12-01 |
| [#265](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/265) | Decide whether a preflight-skipped source carries its stored offers | Decision | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#266](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/266) | Remove remaining IT-specific vocabulary from src/ (#179 follow-up) | Bug | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#267](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/267) | Search the profile's own terms before preset terms (B8-B) | Enhancement | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#268](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/268) | Repair pre-existing orphan offers (data migration) | Bug | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#269](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/269) | Refactor plan for run_pipeline (P-034) | Tech debt | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#271](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/271) | Proposal: ROME domain and job suggestions with in-app setup | Feature request | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#272](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/272) | Experience and seniority evidence (P-025 remainder) | Enhancement | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#273](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/273) | Measure France Travail web description length on stored offers | Validation | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#274](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/274) | Translate the circuit-breaker pause reason | Bug | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#276](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/276) | Profile v1 fields still drive the hard filter | Enhancement | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#277](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/277) | ai/storage.py and linkedin/staging.py swallow OperationalError | Bug | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#278](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/278) | Proposal: read employers' boards found in collected offers | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#279](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/279) | Dashboard: freeze-aware empty-state run link and scanner control | Bug | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#280](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/280) | Work down the mypy baseline | Tech debt | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#281](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/281) | Validate ranking relevance of the final list across profiles | Validation | P1 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#282](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/282) | Verify that profile changes propagate to discovery, filters and the list | Validation | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#283](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/283) | Dashboard may show 'Running…' 10–20 s after a run ended | Bug | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#284](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/284) | Proposal: keep user data outside the installation folder | Feature request | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#285](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/285) | Decide on code signing for the Windows installer | Decision | P2 | Pending investigation (owner decision expected: code-signing purchase) | — | — | — | — | — | — | — | 2026-12-01 |
| [#286](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/286) | Verify lab isolation and the approve / rollback / deactivate workflow | Validation | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#287](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/287) | Expiry counts an offer missing after its query or board was removed | Bug | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#288](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/288) | A startup catch-up run can be followed within the hour by the next period's run | Bug | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#289](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/289) | Clean derived-table orphans and legacy inactive rows (data hygiene) | Enhancement | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#290](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/290) | Proposal: import a CV to draft the profile | Feature request | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#291](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/291) | Proposal: AI setup in the app and grounded offer analysis (2.1) | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#292](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/292) | Proposal: tailored CV and cover letter drafts | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#293](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/293) | Proposal: 'more like this' discovery with yield tracking | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#294](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/294) | Proposal: on-demand translation of postings | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#295](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/295) | Proposal: disagreement browser and strategy comparison on the Quality page | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#296](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/296) | Proposal: Spanish, Italian and German interface (beta) | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#297](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/297) | Proposal: compare offers and saved views on the Jobs page | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#298](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/298) | Proposal: paste a job URL to add one offer | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#299](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/299) | Proposal: more official sources (La Bonne Alternance, public sector) | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#300](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/300) | Proposal: check for application updates | Feature request | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#301](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/301) | France Travail credentials in the UI when API access reopens | Enhancement | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#302](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/302) | Occupation layers L6–L8 (deferred) | Enhancement | P3 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#322](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/322) | HelloWork reads 3 of the ~20 offers on each listing page | Enhancement | P1 | Red Team review: revised plan round 3 (R1, R2 REQUEST_CHANGES) | orchestrator | `fix/322-hellowork-full-listing-pages` | [plan](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/blob/fix/322-hellowork-full-listing-pages/docs/automation/plans/issue-322-plan.md) | R1, R2 REQUEST_CHANGES | [#329](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/329) | green | — | 2026-12-01 |
| [#323](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/323) | Validate France Travail web for users without API credentials | Validation | P1 | Awaiting user decision: #323 Q4 (only the owner merges #330); combined review pending | orchestrator | `feat/323-validate-france-travail-web` | — | pending | [#330](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/330) | green | — | 2026-12-01 |
| [#324](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/324) | Sources page shows 'Collectée' and an English reason while collection is paused | Bug | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#325](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/325) | /api/dashboard takes ~21 s with ~6,600 stored offers | Enhancement | P2 | Pending investigation | — | — | — | — | — | — | — | 2026-12-01 |
| [#333](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/333) | Issue automation: issue manager, Strategy Red Team, decision and issue registries | Enhancement | P1 | Implementing | orchestrator | `feat/333-issue-automation` | [plan](plans/issue-333-plan.md) | — | — | [#334](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/334) | green | — | 2026-12-01 |

## Recently closed

| Issue | Title | How it closed | PR | Merge commit | Date |
|---|---|---|---|---|---|
| [#275](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/275) | Fix flaky test_use_ai_recorded_in_run_stats_immediately | Merged (validation issue): Red Team plan APPROVE R1, final APPROVE at 03bfead | [#336](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/336) | `140546d` | 2026-12-01 |
| — (no issue; owner OK pending) | react-router advisories failed the required `frontend` audit | Merged: Red Team plan APPROVE R1 (correction applied), final APPROVE at 627005a | [#335](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/335) | `28e9596` | 2026-12-01 |
| [#320](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/320) | Settings: let the user reactivate a validated collector | Merged (existing PR, C2): R1 REQUEST_CHANGES (toast wording), R2 APPROVE | [#327](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/327) | `1118225` | 2026-12-01 |
| [#321](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/issues/321) | A run that skipped France Travail after a failed login reports successful | Merged (existing PR, C2): combined review APPROVE | [#328](https://github.com/ItackFPS/Find-Your-Job-With-AI-Public/pull/328) | `2b3c59c` | 2026-12-01 |
