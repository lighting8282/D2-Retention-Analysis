# Does a regular fireteam keep Destiny 2 players playing?

A product-analytics case study on player retention, built from the public
Bungie.net API: cohort retention, a churn definition, a social-engagement
funnel, Kaplan–Meier and Cox survival models, and propensity matching to
separate the effect of fireteams from the kind of player who forms them.

**Read the report:** https://lighting8282.github.io/D2-Retention-Analysis/
(the same file as `D2 Player Retention Analysis Report.html` here, self-contained).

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
