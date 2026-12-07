"""Survival and selection-effect methods for the D2 retention report.

Kept small and explicit on purpose: logistic regression is fitted directly
with scipy so every step of the propensity model is visible.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.statistics import logrank_test, proportional_hazard_test
from scipy.optimize import minimize
from scipy.special import expit

COVARIATES = [
    "log_n_early", "early_days_active", "log_early_hours", "share_pvp", "share_gambit",
    "share_endgame", "log_pre_week", "log_n_pgcr", "after_launch",
    "plat_xbox", "plat_steam", "plat_other",
]

LABELS = {
    "regular": "Regular fireteam (first 14 days)",
    "log_n_early": "log(1 + activities, days 0-13)",
    "early_days_active": "Active days, days 0-13",
    "log_early_hours": "log(1 + hours played, days 0-13)",
    "share_pvp": "Share of activities in PvP",
    "share_gambit": "Share in Gambit",
    "share_endgame": "Share in raids and dungeons",
    "log_pre_week": "log(1 + activities, week before recruitment)",
    "log_n_pgcr": "log(1 + PGCRs sampled), measurement opportunity",
    "after_launch": "Recruited after Episode Revenant launch",
    "plat_xbox": "Xbox (vs PlayStation)",
    "plat_steam": "Steam (vs PlayStation)",
    "plat_other": "Epic / other (vs PlayStation)",
}


def design(players: pd.DataFrame) -> pd.DataFrame:
    """Model frame: landmark survivors with complete covariates."""
    p = players[players["landmark"]].copy()
    p["log_n_early"] = np.log1p(p["n_early"])
    p["log_early_hours"] = np.log1p(p["early_hours"])
    p["log_pre_week"] = np.log1p(p["pre_week_acts"])
    p["log_n_pgcr"] = np.log1p(p["n_pgcr"])
    p["plat_xbox"] = (p["platform"] == "Xbox").astype(int)
    p["plat_steam"] = (p["platform"] == "Steam").astype(int)
    p["plat_other"] = (~p["platform"].isin(["Xbox", "Steam", "PlayStation"])).astype(int)
    cols = ["T", "event", "regular", "weight", "week_stratum"] + COVARIATES
    return p[cols].dropna()


# ---- Kaplan-Meier -------------------------------------------------------------

def km_by(df, group="regular", T="T", E="event", weights=None, at=(90, 180, 365)):
    """KM fits per group, survival at chosen days, and a log-rank test."""
    fits, rows = {}, []
    for g, d in df.groupby(group):
        k = KaplanMeierFitter(label=str(g))
        k.fit(d[T], d[E], weights=None if weights is None else d[weights])
        fits[g] = k
        ci = k.confidence_interval_survival_function_
        for t in at:
            s = float(k.survival_function_at_times(t).iloc[0])
            idx = ci.index[ci.index <= t].max()
            lo, hi = ci.loc[idx].values
            rows.append({group: g, "day_after_landmark": t, "retained": s, "lo": lo, "hi": hi})
        rows.append({group: g, "day_after_landmark": "median", "retained": k.median_survival_time_,
                     "lo": np.nan, "hi": np.nan})
    a, b = [df[df[group] == g] for g in sorted(df[group].unique())[:2]]
    lr = logrank_test(a[T], b[T], a[E], b[E])
    return fits, pd.DataFrame(rows), lr


# ---- Cox ----------------------------------------------------------------------

def cox(df, covariates, strata=None, weights=None, cluster=None, penalizer=0.01):
    cols = ["T", "event"] + covariates + ([strata] if strata else []) + \
           ([weights] if weights else []) + ([cluster] if cluster else [])
    d = df[cols].copy()
    d["T"] = d["T"].clip(lower=1e-3)
    m = CoxPHFitter(penalizer=penalizer)
    m.fit(d, "T", "event", strata=[strata] if strata else None, weights_col=weights,
          cluster_col=cluster, robust=bool(weights or cluster))
    return m, d


def ph_test(model, d):
    """Schoenfeld-residual test of proportional hazards, per covariate."""
    r = proportional_hazard_test(model, d, time_transform="rank")
    return r.summary[["test_statistic", "p"]]


# ---- propensity score ---------------------------------------------------------

def fit_logit(X: np.ndarray, y: np.ndarray, l2=1e-3):
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1
    Z = np.column_stack([np.ones(len(X)), (X - mu) / sd])

    def nll(b):
        eta = Z @ b
        return np.sum(np.logaddexp(0, eta) - y * eta) + l2 * np.sum(b[1:] ** 2)

    def grad(b):
        g = Z.T @ (expit(Z @ b) - y)
        g[1:] += 2 * l2 * b[1:]
        return g

    res = minimize(nll, np.zeros(Z.shape[1]), jac=grad, method="BFGS")
    if not res.success:
        raise RuntimeError(res.message)
    return expit(Z @ res.x), res


def smd(x, t, w=None):
    """Standardised mean difference, treated vs control (pooled unweighted SD)."""
    w = np.ones(len(x)) if w is None else w
    m1 = np.average(x[t == 1], weights=w[t == 1])
    m0 = np.average(x[t == 0], weights=w[t == 0])
    s = np.sqrt((x[t == 1].var() + x[t == 0].var()) / 2)
    return 0.0 if s == 0 else (m1 - m0) / s


def match(df, covariates, treat="regular", caliper_sd=0.2, seed=0):
    """1:1 nearest-neighbour matching on the logit propensity, without replacement."""
    X = df[covariates].to_numpy(float)
    t = df[treat].to_numpy()
    ps, res = fit_logit(X, t)
    logit = np.log(ps / (1 - ps))
    cal = caliper_sd * logit.std()
    rng = np.random.default_rng(seed)
    treated = rng.permutation(np.flatnonzero(t == 1))
    pool = set(np.flatnonzero(t == 0))
    pairs = []
    for i in treated:
        if not pool:
            break
        cand = np.fromiter(pool, int)
        j = cand[np.argmin(np.abs(logit[cand] - logit[i]))]
        if abs(logit[j] - logit[i]) <= cal:
            pairs.append((i, j))
            pool.remove(j)
    idx = [k for p in pairs for k in p]
    m = df.iloc[idx].copy()
    m["pair"] = np.repeat(np.arange(len(pairs)), 2)
    out = df.copy()
    out["ps"] = ps
    bal = pd.DataFrame({
        "covariate": [LABELS.get(c, c) for c in covariates],
        "smd_before": [smd(df[c].to_numpy(float), t) for c in covariates],
        "smd_after": [smd(m[c].to_numpy(float), m[treat].to_numpy()) for c in covariates],
    })
    info = {"treated": int(t.sum()), "matched_pairs": len(pairs), "caliper_logit": cal,
            "dropped_treated": int(t.sum()) - len(pairs)}
    return m, out, bal, info


# ---- sensitivity to unmeasured confounding --------------------------------------

def e_value_hr(hr, lo=None, hi=None):
    """E-value for a hazard ratio with a common outcome (VanderWeele & Ding 2017).

    The HR is first mapped to an approximate risk ratio, then
    E = RR + sqrt(RR * (RR - 1)) on the side away from 1.
    """
    def rr(h):
        return (1 - 0.5 ** np.sqrt(h)) / (1 - 0.5 ** np.sqrt(1 / h))

    def ev(r):
        r = 1 / r if r < 1 else r
        return r + np.sqrt(r * (r - 1))

    point = ev(rr(hr))
    bound = None
    if lo is not None and hi is not None:
        near = hi if hr < 1 else lo
        bound = 1.0 if (lo <= 1 <= hi) else ev(rr(near))
    return point, bound
