# Does a regular fireteam keep Destiny 2 players playing?

A product-analytics case study on player retention, built from the public
Bungie.net API: cohort retention, a churn definition, a social-engagement
funnel, Kaplan–Meier and Cox survival models, and propensity matching to
separate the effect of fireteams from the kind of player who forms them.

**Read the report:** https://lighting8282.github.io/D2-Retention-Analysis/
(the same file as `D2 Player Retention Analysis Report.html` here, self-contained).

## In brief

- **Question.** Players who keep playing with the same people in their first
  two weeks lapse a little less often (58% against 51% still playing 90 days
  later). Is that the group, or the kind of player who forms one? Should the
  game build features that create repeat groups?
- **Data.** 1,000 players, each drawn from a random activity in
  September–October 2024 and followed for more than two years; the 829 still
  playing at day 14 enter the survival models.
- **Answer: no clear benefit, so don't fund it yet.** After adjusting for what was fixed before recruitment,
  the lapse hazard ratio is 0.96 (95% CI 0.83–1.12): about 4% lower lapse risk,
  with a range that includes no effect at all. Holding early activity equal it
  is 1.06 (0.91–1.24). A possible benefit for lighter players is a hint, not a
  finding: it rests on 42 heavily weighted players.
- **Recommendation.** Do not fund repeat-group features as a retention lever on
  this evidence. If the feature is wanted anyway, run a cheap
  cluster-randomised test of a "play again with this fireteam" prompt, aimed
  at lighter players, with active days over 12 weeks as the outcome.
- **Validation.** The first crawl was audited from its output and fixed;
  every data check re-runs on render; the cohort's monthly trend is reconciled
  against published Steam player counts; the conclusions went through an
  adversarial review that overturned the first draft's headline.

![Share of players not yet churned, by whether they had a regular fireteam in their first 14 days](images/km-survival.png)

*Players with a regular fireteam (blue) last a little longer early on, but the
curves meet about 16 months in, and over the whole period the difference is
not statistically significant (log-rank p = 0.31).*

**Skills shown:** framing a product question, sampling design and weighting,
cohort retention, churn definition, funnel analysis, survival analysis
(Kaplan–Meier, Cox), causal checks (propensity matching, overlap weights,
E-values), data validation, experiment design, Python (pandas, lifelines),
Quarto.

## What is in here

| File | Role |
|---|---|
| `D2 Player Retention Analysis Report.qmd` | The report: question, validation, methods, recommendation, limitations, AI use |
| `crawl.py` | Samples a random cohort from the Bungie API and pulls histories and PGCRs (rate-limited, resumable) |
| `retention.py` | Builds the analysis tables and records every validation check |
| `models.py` | Kaplan–Meier, Cox, propensity matching, balance, E-value |
| `reference/steamcharts_monthly.csv` | Published Steam player counts used to reconcile the cohort's trend |
| `_quarto.yml` | Render settings (`freeze: auto`, so re-renders never call the API) |
| `_freeze/` | Stored cell results, so the report re-renders without the (gitignored) raw data |
| `index.html`, `.nojekyll` | GitHub Pages entry point: sends the site's root to the report |
| `images/` | Chart used in this README (copied from the rendered report) |
| `review/` | The multi-seat adversarial review of the conclusions: brief, each reviewer's report, decisions |

## Reproduce

1. Python 3.13 venv with pandas, pyarrow, requests, python-dotenv, matplotlib,
   scipy, lifelines and jupyter.
2. A UTF-8 `.env` with `BUNGIE_API_KEY=...` and `HASH_SALT=...` (PowerShell 5.1
   `>` writes UTF-16, which python-dotenv cannot read).
3. Crawl (about 2 hours at 12 requests/s), then render:

```
python crawl.py --start 2024-09-02 --end 2024-10-28 --per-week 170 --max-players 1000 --early-pgcrs 40 --seed 0 --out data/v2
QUARTO_PYTHON=.venv/Scripts/python.exe quarto render "D2 Player Retention Analysis Report.qmd"
```

Raw API data stays out of the repo (`data/` is gitignored): player ids are
salted hashes, but the raw responses contain real gamertags.
