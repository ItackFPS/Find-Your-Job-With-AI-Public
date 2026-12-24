# Architecture Decision Records

Short records of decisions that are hard to reverse, surprising without context, and
the result of a real trade-off. Format: sequential `NNNN-slug.md`, a title and a few
sentences on the context, the decision and why.
Each ADR cites where the decision lives in code; if code and an ADR disagree, the code
is the source of truth and the ADR must be updated or superseded.

| ADR | Decision |
|---|---|
| [0001](0001-deterministic-gates-before-optional-ai.md) | Deterministic gates decide eligibility; AI stages are opt-in and fail-open (amended: AI stages removed, 2026-12-21) |
| [0002](0002-stored-score-is-deterministic.md) | The stored job score is the deterministic score; later stages rank per run |
| [0003](0003-hybrid-scoring-with-dealbreaker-gates.md) | Scoring is a weighted composite with multiplicative dealbreaker gates |
| [0004](0004-education-and-experience-ceilings.md) | Stated education and experience above the profile's maximum hard-reject |
| [0005](0005-ordered-location-preferences.md) | Location preferences are an ordered list resolved by one shared resolver |
| [0006](0006-location-first-notification-routing.md) | ~~Job notifications are routed by location, one channel per job, no fallback~~ (superseded: notifications removed in 2.0) |
| [0007](0007-evaluation-harness-outside-production-path.md) | ~~The evaluation harness lives outside the production path and replays the real functions~~ (abandoned: code removed, 2026-12-21) |
| [0008](0008-decision-journal.md) | ~~Every job gets an auditable, versioned decision record (observability only, fail-open)~~ (abandoned: code removed, 2026-12-21) |
| [0009](0009-feedback-journal.md) | ~~Feedback is an append-only journal of facts, linked to the decision it reacts to~~ (abandoned: code removed, 2026-12-21) |
| [0010](0010-disagreement-and-abstention.md) | ~~Signals are compared; uncertainty becomes `review`, never a rejection~~ (abandoned: code removed; missing information keeps the offer, 2026-12-21) |
| [0011](0011-experiment-lab.md) | ~~Strategy changes are tested in a separate lab and promoted only by explicit human approval~~ (abandoned: code removed, 2026-12-21) |
| [0012](0012-freshness-dates.md) | Listing age comes from the source date, else our first sighting — never the last collection |
| [0013](0013-distance-and-remote-policy-location.md) | Location is matched on distance from home and a typed remote policy (supersedes 0005 once a home is set; amended: the radius applies to hybrid offers, 2026-12-22) |
| [0014](0014-learning-planes-and-invariants.md) | ~~Learning is split into four planes (personal, engine, market, operational) bound by shared invariants~~ (abandoned: planes removed, 2026-12-21) |
| [0015](0015-privacy-retention-and-erasure.md) | Personal data has four in-app actions; erasure is a resumable job verified before success (supersedes 0009's owner-side erasure) (amended: one privacy action left, 2026-12-21) |
| [0016](0016-signal-capture-and-delivery.md) | ~~Only visible exposure is logged; durable actions go through an acknowledged, ordered outbox~~ (abandoned: code removed, 2026-12-21) |
| [0017](0017-validity-constraints-and-hiding.md) | Offer validity is operational; only strong user constraints reject; weak ones rank; Hide is list management (amended: Hide and the rank mode removed, 2026-12-21) |
| [0018](0018-personal-preference-model.md) | Personal preferences are a bounded Bayesian model that only reorders accepted offers (superseded by 0034) |
| [0019](0019-shadow-evaluation-and-health-monitor.md) | Personal ranking activates only on positive shadow evidence and pauses itself more easily than it activates (superseded by 0034) |
| [0020](0020-two-promotion-regimes.md) | ~~Personal learning updates itself within bounds; global strategy changes still need the lab (amends 0011)~~ (abandoned: code removed, 2026-12-21) |
| [0021](0021-labels-are-developer-instruments.md) | ~~Labels are developer and release instruments, never a user prerequisite~~ (abandoned: harness removed, 2026-12-21) |
| [0022](0022-knowledge-packs.md) | ~~Shared intelligence travels only in versioned, read-only knowledge packs shipped with releases~~ (abandoned: out of scope, 2026-12-21) |
| [0023](0023-occupation-model.md) | Offers get a ROME occupation (structured first, then a calibrated per-code classifier); similarity, transferable skills and feasibility stay separate |
| [0024](0024-market-plane-and-salary-comparability.md) | ~~Market figures describe the collected sample with their coverage; salaries compare only inside one comparability class~~ (abandoned: out of scope, 2026-12-21) |
| [0025](0025-self-monitoring.md) | ~~The application monitors its own pipeline with detectors and alerts; it never modifies itself silently~~ (abandoned: code removed, 2026-12-21) |
| [0026](0026-home-lanes.md) | ~~Home shows three labelled lanes; exploration and outside-criteria offers are capped and explained~~ (abandoned: strict filters, 2026-12-21) |
| [0027](0027-roadmap-rescope.md) | ~~The learning stages L1–L9 replace Phase 4 and run before the remaining P3, P5–P7 work; P7 gains learning gates~~ (superseded by docs/vision.md, 2026-12-21) |
| [0028](0028-release-2.0-before-occupation-layers.md) | ~~2.0 ships after P3, minimum P6 and P7; L6–L8 move to 2.x; a temporary multi-profile gate covers 2.0~~ (superseded by docs/vision.md, 2026-12-21) |
| [0029](0029-profession-agnostic-discovery.md) | Discovery, filtering and scoring assume no profession; line-of-work vocabulary lives in presets (amends 0028's IT scope) |
| [0032](0032-temporary-collection-freeze.md) | Collection is frozen until each collector is validated and turned back on by the user; an update never reactivates one (superseded by 0037) |
| [0034](0034-remove-personal-learning.md) | The personal learning module (personal model, shadow ranking, activation, Découverte) is removed |
| [0035](0035-persistent-job-list.md) | The job list is persistent: every run carries the stored offers of enabled sources; offers leave only by an explicit rule (expiry incl. a 30-day age cap, source off, hidden, profile) |
| [0036](0036-job-sources.md) | Job sources: France Travail API and website kept, Indeed and HelloWork opt-in, EURES and LinkedIn removed, Jooble not added; keyed or unofficial channels ship off (amended by 0037) |
| [0037](0037-every-source-on-manual-searches-simpler-privacy.md) | Every configured source is on (no freeze, no opt-in), searches start by hand, the wizard and Paramètres are simplified, the model downloads at start (amended by 0038) |
| [0038](0038-collect-at-sign-in.md) | HelloWork is collected once a day at Windows sign-in when the user adds the startup shortcut; searches stay manual |
| [0039](0039-seen-offers.md) | The app remembers which offers were opened, per offer and for display only: the Nouveautés view; erased with the activity |
| [0040](0040-list-order-by-age.md) | The offers list is ordered by score less a penalty for age (up to 0.10 at 30 days); scores and tiers do not change |
| [0041](0041-level-factor.md) | One level factor, read from the title, the years asked and the wording, replaces seniority and experience; new weights, tier limits and top of the scale (amends 0003 and 0005) |
