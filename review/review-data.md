# Data and definitions review (seat: Sonnet, read-only)

Condensed copy: findings and numbers kept, wording shortened. The seat reproduced every headline
number first (n = 944 / 829, 756 events, HR 1.06, matched 1.06 on 258 pairs, KM 57.9 vs 50.6%,
ESS 198, 85.4% of churners returning).

## Findings, most severe first

**1. "The data rule out a large benefit" fails in the report's own target population. Serious,
near-fatal for the wording and the power table. VERIFIED.** §2 says the target is the typical
active player (sampling weights). Weighted adjusted HR 0.93 (0.71-1.22) allows a 29% lower
hazard; weighted unadjusted 0.69 (0.56-0.85); weighted pre-exposure 0.76 (0.60-0.96); weighted,
active days only, 0.78 (0.62-0.97). "Active days absorb the effect" holds only unweighted. At
HR 0.71 the best case is about 10 points and the sample several times smaller.

**2. The adjustment set includes a variable measured with the exposure. Serious. VERIFIED.**
early_days_active covers days 0-13 and is mechanically coupled to the exposure (none of the 15
one-day players can be regular). Pre-exposure only: 0.96 (0.83-1.12). The causal reading depends
on a DAG the data cannot settle.

**3. The exposure measures established partnerships, not new repeat groups. Serious. VERIFIED
(pgcr_entries).** Regular pairs share a median of 10 sampled PGCRs in 14 days; 14% of
fireteamIds recur across instances, so the id behaves like a persistent party id. In a veteran
cohort "regular" mostly means "has a standing friend or clan partner". The feature (turn
matchmade strangers into repeat groups) is a different intervention.

**4. The null hides a dose-response pattern in the wrong direction. Serious. VERIFIED.** Top mate
on >= N days, report covariates: N=2 1.06, 3 1.15, 4 1.18, 5 1.27 (1.06-1.52), 6 1.27; weighted
N=5 1.39 (1.09-1.78). Three levels: 2-4 days 0.97 (0.82-1.16), >= 5 days 1.25 (1.03-1.53).
share_grouped (continuous) 1.30 (0.98-1.72). 114 of 511 regulars sit at exactly 2 days.
Candidates: churn-together, or an artefact of conditioning on active days.

**5. Exposure misclassification is large and tied to engagement. Serious. VERIFIED (simulation
and coverage bands).** Median PGCR coverage 54%, a quarter below 29%. Subsampling the 247 fully
covered players: the regular flag survives 81% of the time at 50% coverage, 64% at 30%, 48% at
20%. Regular prevalence is 68% below 35% coverage and 38% at full coverage, so the error is not
simple noise. HR by coverage band: >= 0.5 0.87 (0.70-1.10); full 0.84 (0.57-1.24); < 0.35 1.08
(0.82-1.41).

**6. The matched estimate depends on the random seed. Serious. VERIFIED.** Seeds 0-4: 1.06,
1.14, 1.23, 1.03, 1.05; seed 2 is 1.23 (1.02-1.47).

**7. Weights floor out for sporadic players; the p99 trim does nothing. VERIFIED.** Inclusion
uses one prior week plus the recruiting activity, so 27 players with no prior-week play share
the floor and monthly players are not told apart from weekly ones. 33 players tie at the maximum
weight; capping at p99 or not gives the same HR (0.927). Launch-week id share 22% vs 12.8% of
recruits; correcting barely moves the HR (0.933). 202 mode-0 recruits have miscounted weights.

**8. Exclusions are not random. Minor. VERIFIED.** 54 of 998 dropped (46 deleted-character, 8 no
activity; 2 paging-cap players were never in the 998). 26 of the 54 have later activity (median
first return day 25, median 584 later activities). Mode-0 share 28% among excluded vs 22%
overall. Direction unknown; bound it.

**9. The ">12 entries" filter is mislabelled. Minor. VERIFIED.** The 903 excluded PGCRs are mostly
Control quickplay (mode 73: 362), mode 91 (163) and mode 44 (137); raids and dungeons only ~116;
median 13 entries, i.e. a 6v6 with backfill, not a bot. HR unchanged at caps of 16 or 30 (1.053
vs 1.063).

**10. Churn is time to first lapse. Minor; the null survives. VERIFIED.** Permanent churn (final
>= 56 days quiet) HR 1.09 (0.89-1.33); share of active weeks 2-104 differs by -0.02 +/- 0.046
adjusted. Call the outcome "lapse".

**11. Prose and numbers.** The 0.84 variant is a full-coverage subset, not a reweight. "Four
ways" counts the sensitivity variants as a method. The 4.3-point best case coincides with the
matched day-180 difference (-4.3); label both.

## What holds up
The null on the standard adjusted binary measure: robust to churn outcome, gap, the 12-entry cap,
the 12-hour rule (8 players flip) and penalizer 0 (1.07). Recruitment and data integrity, join
checks, weight arithmetic, KM, log-rank, MDHR 0.81 and the funnel all reproduce. The Steam
reconciliation (r 0.94, Spearman 0.86, 0.89 without June 2026, negative lagged placebos)
validates timestamp alignment, not churn.

## Questions for the author
1. Estimand: weighted co-primary, "up to ~29% benefit not excluded" (recommended) / unweighted,
   claim restricted to heavy players / both, no choice.
2. Adjustment set: pre-exposure primary, active days as labelled mediation sensitivity
   (recommended) / current set plus a DAG.
3. Recommendation: "evidence insufficient to fund; run the test" (recommended) / "do not fund"
   with caveats.
