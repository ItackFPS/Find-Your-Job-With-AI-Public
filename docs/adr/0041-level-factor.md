# 0041 — One level factor reads the title, the years and the words of an offer

Status: accepted (owner decision of 2026-12-24, after comparing the first 30 offers before and after). Amends
[0003](0003-hybrid-scoring-with-dealbreaker-gates.md) and [0005](0005-ordered-location-preferences.md).

## Context
Two factors described the same thing, the level an offer wants: `seniority_match` read the title,
`experience_fit` the number of years. Most offers state neither: on a real list of 360, 200 got the neutral
value for both, a quarter of the score that separated nothing. Many of them say it in words ("débutant
accepté", "expérience significative").

## Decision
- `level_fit` replaces both. It takes the strongest evidence available: a title above the target levels (0,
  which also fires the seniority gate); the years asked, on the same curve as before; a title at a target
  level; the wording (entry 0.9, experienced 0.3); else 0.5.
- The wording (`src/pipeline/level_wording.py`) counts only when the highest target level is junior or below.
  It ranks and never rejects: no filter or gate reads it.
- Weights: location 0.35, domain 0.25, skills 0.25, level 0.15.
- `top_location_bonus` goes from 0.08 to 0.10. With the new weights, 0.08 let a remote offer with every skill
  pass an offer at the nearest place with none.
- Weights plus bonus can now pass 1.0 more often, and cutting there made the best nearby offers tie. After the
  gates, scores above 0.90 are compressed so that a perfect offer with the full bonus gets exactly 1.0.
- The tier limits 80/72/65 become 84/75/67, so that each tier keeps about its share of offers. 60 stays: it
  decides what is shown.

## Rejected
- Wording as a filter: "expérience significative" is too vague to hide an offer.
- Cutting at 1.0: 5 of the 360 offers tied at 100, and an offer asking for one year no longer passed one
  asking for three.
- A smaller bonus: it breaks the rule that the nearest place comes first.

## Consequences
- On the same 360 offers, 241 carry evidence about the level instead of 160; 18 of the first 20 and 28 of the
  first 30 are kept; 19 offers pass 60 and 2 fall below it.
- A search made before this change keeps its stored scores and its two old factors; the offer page still names
  them. Its tiers use the new limits until the next search.
- An edited `scoring.yaml` without a `level_fit` section keeps working: its two old weights are added together
  and its experience curve is used.
