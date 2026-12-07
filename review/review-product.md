# Product-decision review, contrarian (seat: Opus, read-only)

Condensed copy: findings and numbers kept, wording shortened. This seat first ran on Fable,
which stopped early (out of usage credits); it was re-run on Opus.

## Findings, most severe first

**F1. "Rules out a large benefit" and "best case 11%" hold only for the wrong population.
Serious, near-fatal for "don't fund". VERIFIED.** The bound is the matched ATT: the effect on
the less-engaged half of regular-fireteam players in a heavy-skewed sample. A feature targets
players without a regular fireteam, who are lighter. For them: sampling-weighted adjusted Cox
0.93 (0.71-1.22); ATC x sampling weights with covariates 0.80 (0.58-1.09), ESS 57 / 91, not
credible either way; pre-day-0 adjustment, sampling-weighted, 0.76 (0.60-0.96), p 0.02
(unweighted 0.96). Fix: "no benefit among established, mostly heavy players; inconclusive for
typical and light players"; best case from the widest credible interval; show both estimands.

**F2. The power table overstates the cost of a test. Serious. VERIFIED.** Report arithmetic
reproduced exactly (4.29 points; 211,659 / 52,948 / 23,545). With the weighted baseline (23.8%
180-day retention for non-regular players): HR 0.89 -> +4.1 pts, 43,453 / 172,828 per arm at
20% / 10% conversion; HR 0.81 -> +7.5, 13,052 / 51,683; HR 0.71 -> +12.3, 4,875 / 19,191.
CUPED will not help (early covariates explain R^2 = 0.07 of 180-day retention).

**F3. The encouragement instrument is not valid as written. Serious. GUESS (design).**
Exclusion: a "play again with this fireteam" prompt also nudges play, raising active days with
or without a repeat mate, so the Wald ratio credits fireteams with the prompt's engagement
effect. Interference: prompted players pull control-arm mates into repeat groups, biasing ITT
toward 0; randomise by cluster (clan or co-play component). First stage is the difference in
formation rates (control base rate 54%), not "the share the prompt converts". Fix: ITT of the
feature as the decision metric; the ratio only as the per-complier effect of the prompt.

**F4. 180-day first-lapse retention is the wrong primary test metric. Serious. GUESS on design,
VERIFIED on facts.** Six-month wait; outcome is a first lapse with 85% returning; §1's revenue
framing has no measure. Fix: active days over 8-12 weeks primary; lapse hazard secondary;
season-pass or expansion purchase as guardrail.

**F5. Summary and §9 claim more than §8.4 shows. VERIFIED.** "Only variant below 1" was wrong
(0.93 also); "rule out a large benefit" conflicts with intervals 0.71-1.22 and 0.57-1.24;
"explained by how much they already played" is causal wording; "random cohort of 1,000 active
players" is 1,000 random activities.

**F6. Launch-cohort advice is partly calendar confounding. VERIFIED.** The week-12 heatmap
contrast compares Nov-Dec 2024 with Jan 2025. Same calendar month, monthly active share pre- vs
post-launch recruits: Dec 2024 70.4 vs 69.3%; Jan 2025 67.6 vs 64.6%; Feb 72.6 vs 71.6%; Jun 2025
59.5 vs 50.9%. Mostly 1-3 points. HR 1.23 rests on 3 weekly strata and is non-proportional
(Schoenfeld p 0.065). "Arrive with a launch" is wrong (sampled from launch-week activities);
"inflates acquisition numbers" is unsupported. Fix: keep the dashboard split; drop the
acquisition claim; report the same-month comparison.

**F7. "Watch early active days" is weak and aimed at the wrong stage. VERIFIED.** C-index 0.60
for active days alone, 0.61 for the whole model. Day 0 is a random activity, so the usable form
is a rolling 14-day active-days count. "Onboarding" is wrong: no new players. Active days
correlate 0.84-0.85 with activities and hours; cite the standalone HR (0.92).

**F8. Limitations.** Missing: the estimand gap; spillover to mates; no spend outcome; external
validity (a 2024 cohort in a shrinking game); MDHR 0.81 is unweighted. Overstated: "many of them
for years" (no account-age data; history goes back one week before recruitment).

## What holds up
The unweighted null extends beyond first lapse. Adjusted differences, regular vs not: active
weeks in the first year after day 14 -1.1 (-3.5 to +1.4); active days -10.8 (-23.8 to +2.1);
log hours -0.15 (-0.34 to +0.04); active in the first 28 days of the Heresy, Edge of Fate and
Renegades launches -0.7, -0.6, -1.5 points (CIs about +/-6-7); return after a lapse +3.7
(-2.0 to +9.5). No heavy-vs-light interaction (HR 0.91, p 0.54). Impact arithmetic correct as
computed. "Don't fund it for established players on retention grounds" survives; "don't fund
it" in general does not.

## Questions for the author
1. Framing: "no retention case among established players; inconclusive for typical and light
   players; build only the cheap prompt as a cluster-randomised ITT test" (recommended) / keep
   "don't fund" / test only, no verdict.
2. Headline estimand: ATT and weighted/ATC side by side, best case from the widest credible
   interval (recommended) / matched ATT with caveat.
3. Test metric: ITT on active days over 8-12 weeks, lapse secondary, purchase guardrail
   (recommended) / 180-day retention / revenue proxy.
4. Early engagement in the Summary: pre-day-0 and full adjustment side by side, stating the
   assumption each makes (recommended) / full adjustment only.
