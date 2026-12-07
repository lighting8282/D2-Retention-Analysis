# Adversarial review of the D2 retention report's conclusions

You are an adversarial reviewer. Find what is wrong, overstated or silently assumed in the
conclusions, so the author can fix it before publishing. Do not be polite; be precise. A vague
worry ("this might be confounded") is not a finding: give the concrete mechanism, the direction
of bias, and a check that would settle it.

## Read (read-only: modify nothing in the project)
Project root: `C:\Users\turtl\OneDrive\Documents\important stuff\Github Stuff\Bungie API\D2 Player Retenion Analysis`
- The report source: `D2 Player Retention Analysis Report.qmd`.
- The rendered report with every number filled in: `D2 Player Retention Analysis Report.md`.
- Table building and every validation check: `retention.py`.
- Models (KM, Cox, propensity matching, E-value): `models.py`.
- The crawler: `crawl.py` (how the sample was drawn).
- Data: `data/v2/*.parquet` and `data/v2/manifest.json`. You may load them in Python with
  `.venv/Scripts/python.exe` (pandas, lifelines, scipy are installed) and run your own checks.
  `from retention import build; t = build("data/v2")` gives `t.players` (one row per player),
  `t.history`, `t.checks_df()`. `import models as M; D = M.design(t.players)` gives the model frame.
- Write any scratch files ONLY under `C:\Users\turtl\AppData\Local\Temp\claude\s\089004262991\scratchpad\review\`.
- NEVER open, print or quote `.env` (it holds an API key and a salt). Do not call the Bungie API.

## The claim under review
Among active Destiny 2 players (one random player drawn from each random activity,
2 Sep - 28 Oct 2024, n = 1,000, 944 usable, 829 past the day-14 landmark), having a
"regular fireteam" (same fireteamId with the same person on >= 2 UTC days, in up to 40 sampled
PGCRs from days 0-13) does not predict lower churn after day 14 once early engagement is held
equal. Churn = start of the first 28-day gap with no activity.
- Unadjusted Cox HR 0.93 (n.s.), adjusted 1.06 (0.91-1.24), 258 matched pairs 1.06 (0.89-1.28),
  IPW-ATT 1.12 (0.93-1.34); 10 sensitivity variants, none significant; two that up-weight
  lighter players are below 1 (0.84, 0.93).
- Recommendation: do not fund repeat-fireteam features as a retention lever; if one is built,
  run a randomised encouragement test (power table in section 9); use early active days as the
  churn early-warning metric; report launch cohorts separately.

## Current state (verified by the orchestrator, 2026-12-06 evening EST)
- The crawl is finished and will not be re-run (rate limits; the user approved one pull).
  Fixes must use the cached data.
- All validation checks in section 4.2 pass or are explained.
- The report has not been published; nothing is pushed.

## Your seat
<SEAT>

## Your output (markdown, <= 1,500 words), as your final message
1. **Findings, most severe first.** For each: the claim or section it hits; what is wrong, as a
   concrete mechanism; the direction it would bias the conclusion; how severe (fatal = the
   conclusion or recommendation flips; serious = it must be fixed or caveated; minor); and the
   check or fix, with the result if you ran it. Mark each finding VERIFIED (you checked it against
   code or data, say how) or GUESS.
2. **What holds up.** One short paragraph: which conclusions survived your attack.
3. **Questions for the author.** Only real choices (not technical questions with one right
   answer), each with 2-3 options and your recommendation first.
