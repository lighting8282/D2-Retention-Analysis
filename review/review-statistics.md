# Statistical-methods review (seat: Opus, read-only)

Condensed copy: findings and numbers kept, the seat's own words shortened in places.
Scripts were run against the cached data (`build("data/v2")`, `M.design`); the seat reproduced
the report's own figures first (unadjusted 0.93, adjusted 1.06, matched 1.06 with 258 pairs,
IPW 1.12).

## Findings, most severe first

**F1. The adjustment set is post-exposure (mediators and colliders). Fatal to the causal reading
and to "rules out >11%". VERIFIED.** Every engagement covariate (activities, active days, hours,
mode shares, PGCRs sampled) is measured in days 0-13, the same window as the exposure. Only
pre-week activity, platform and launch timing come first. A regular fireteam plausibly causes
more play, and more play lowers churn, so adjusting for active days blocks the path a product
feature would work through. Active days are also a collider (fireteam -> days <- latent
commitment -> churn), which biases toward harm: 0.93 becomes 1.06. Given pre-week covariates,
regular players have +1.16 active days in days 0-13. Cox with pre-exposure confounders only:
HR 0.96 (0.83-1.12); adding active days gives 1.02; adding log_n_pgcr gives 1.035; full set 1.06.
Fix: make the pre-exposure model the primary (total effect) estimate; present the
engagement-adjusted one as "no association beyond engagement" (predictive).

**F2. In the report's own target population (sampling-weighted), a protective effect appears.
Serious. VERIFIED but fragile.** Weighted unadjusted 0.69 (0.56-0.85); weighted pre-exposure
0.75 (0.59-0.95); weighted with active days 0.81 (0.63-1.04). Weights: ESS 219 of 829, max 8.2x
mean; dropping the top 5% of weights gives 0.99 (0.81-1.22). Unweighted lightest quartile 0.79
(0.59-1.06), interaction p = 0.18. Reading: neither shown nor excluded for light players;
"do not fund" is too strong, "unproven, test on lighter players" fits.

**F3. "Rules out a benefit larger than 11%" is not a fair reading. Serious. VERIFIED.**
(a) Greedy matching depends on the random treated order: over 200 seeds the matched HR ranges
1.01-1.24 (median 1.11) and the lower limit 0.85-1.04; seed 0 is at the 16th percentile.
(b) Matching with replacement 1.16 (1.02-1.32), SE understated; pair-stratified Cox 1.10
(0.86-1.40). (c) The bound rests on the mediator adjustment and on the less-engaged 53% of
treated players; 74% of players have more than 40 early activities, so the exposure is
misclassified toward 1. (d) Lower limits elsewhere: unadjusted 0.80, pre-exposure 0.83,
weighted 0.71, weighted pre-exposure 0.59. (e) With HR 0.83 the best case is 6.5 points per
converted player and about 23,000 per arm at 20% conversion (report: 4.3 and 53,000).

**F4. Hazards are not proportional; one HR hides an early association. Serious. VERIFIED.**
Schoenfeld p for regular 0.09-0.12. Unadjusted time-split HRs: days 0-90 0.79 (0.64-0.96),
90-365 0.99, 365+ 1.37 (late reversal is depletion of susceptibles, not causal). Adjusted 0.93 /
1.08 / 1.44; pre-exposure 0-90 0.82 (0.67-1.01). Fix: period-specific HRs or RMST at 90/180 days.

**F5. Overlap and IPW depend on the trim. Serious. VERIFIED.** 231 of 489 treated dropped by
matching (median PS 0.75 vs 0.585 matched); 96 treated but 18 controls above PS 0.8; AUC 0.73.
Weights clipped at the pooled p99 (5.34); largest raw weight 53.6. Untrimmed IPW 1.10
(0.80-1.50) with max SMD 0.80; control ESS 52 untrimmed vs 198 trimmed. IPW-ATT with a
pre-exposure PS: 1.01 (0.86-1.19). Fix: overlap weights or a stated rule; show untrimmed.

**F6. The E-value section misses the masking mechanism the analysis itself creates.
VERIFIED.** The collider path in F1 is such a mechanism. Moving 1.06 to 0.89 needs an E-value of
only 1.51; to 0.81, 1.70. Fix: report masking E-values; drop the reassurance.

**F7. Power wording. Minor. VERIFIED.** The MDHR of 0.81 is for an unadjusted comparison; from
actual SEs it is 0.80 adjusted and 0.77 matched. Quote the MDHR of the estimator cited.

**F8. Penalizer and collinearity do not drive the result. Minor. VERIFIED.** Penalizer 0: 1.07;
0.1: 1.04. VIF for regular 1.2, activities 12, hours 9.3; opposite-signed activity HRs are a
collinearity artefact. log_n_pgcr correlates 0.80 with activities and acts as engagement;
removing it gives 1.04. "Active days are the strongest signal" is read off a collinear partial
coefficient (GUESS that the ranking holds univariately).

**F9. Landmark is correct, with one caveat. Minor. VERIFIED.** No immortal time. But 19% of the
115 early churners were regular vs 59% of landmark survivors: conditioning on surviving a window
the exposure may affect. Named in Limitations, not in the Summary.

## What holds up
Under engagement adjustment: no detectable association beyond engagement, robust to churn gap,
exposure definitions, penalizer, launch split and week strata. Landmark design correct. E-value
formula, MDHR and sample-size formula correct. Early active days as a predictor stands. No
analysis shows a protective effect in the unweighted sample. Does not survive: the causal
reading, "rules out >11%", "no variant finds a protective effect", the strength of "do not fund".

## Questions for the author
1. Primary estimand: pre-exposure total effect primary, engagement-adjusted secondary
   (recommended) / engagement-adjusted primary, all claims predictive / both, no primary.
2. Population: report activity-weighted and player-weighted, light-player signal as hypothesis
   (recommended) / activity-weighted only, heavy players stated as the population.
3. Strength: "unproven; if built, encouragement test on lighter players powered for HR ~0.83"
   (recommended) / keep "do not fund" / recommend running the test now.
4. Matching: overlap or IPW weights primary, matching as median across seeds (recommended) /
   single seed with seed range disclosed / drop matching.
