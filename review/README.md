# Adversarial review of the report's conclusions (2026-12-06)

The review followed the plan-review mode: one brief (`review-brief.md`), read-only seats working
in parallel, a merged pass in which every relied-on claim was re-run on the cached data, then
one question gate for the author.

| Seat | Model | File |
|---|---|---|
| Statistical methods | Claude Opus | `review-statistics.md` |
| Data and definitions | Claude Sonnet | `review-data.md` |
| Product decision (contrarian) | Claude Opus (first run on Claude Fable stopped: out of usage credits) | `review-product.md` |

The report's appendix lists every finding and what changed.

## Locked (technical, reviewers agreed and a check confirmed)

| # | Decision |
|---|---|
| L1 | Report two estimands side by side: total effect (pre-recruitment adjustment) and beyond engagement (all days 0-13 covariates) |
| L2 | Report the activity-drawn sample and the sampling-weighted typical player side by side, with the top-5%-weights fragility check |
| L3 | Matching reported as the median of 50 matching orders; overlap weights replace trimmed ATT weights |
| L4 | Time-split hazard ratios (0-90, 90-365, 365+ days after day 14) |
| L5 | E-value section reframed around masking |
| L6 | Test design: cluster randomisation, intent-to-treat on 12-week active days, no IV ratio |
| L7 | Rendered HTML committed (the README links it; it holds aggregates only) |

## Gate

| # | Question | Answer |
|---|---|---|
| D1 | Recommendation framing | "Unproven; test it": do not fund as a retention lever on this evidence; if the feature is wanted, run a cheap cluster-randomised prompt test aimed at lighter players |

Gate closed 2026-12-06.
