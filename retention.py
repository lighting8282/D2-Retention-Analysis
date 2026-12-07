"""Analysis tables for the D2 retention report, built from a crawl.py run folder.

Every join and filter records a check (rows before/after, what was dropped and
why) so the report can show its own validation. Nothing here calls the API.

    from retention import build
    t = build("data/v2")      # t.players, t.history, t.checks, ...
"""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

# ---- definitions (each is argued in the report) ----------------------------
LANDMARK_DAYS = 14      # fireteam behaviour is measured in days [0, 14)
CHURN_GAP_DAYS = 28     # churn = first 28-day stretch with no activity (4 weekly resets)
MAX_FIRETEAM = 6        # largest D2 fireteam
MAX_ENTRIES = 12        # 6v6; bigger = backfilled match or bot / bugged instance
REGULAR_MIN_DAYS = 2    # a "regular" fireteam-mate is seen on >= 2 distinct UTC days

# DestinyActivityModeType groups (primary mode of the activity)
PVP_MODES = {5, 10, 12, 15, 19, 25, 31, 37, 38, 39, 41, 42, 43, 44, 45, 48, 49, 50,
             59, 60, 61, 62, 65, 68, 69, 70, 71, 72, 73, 74, 80, 81, 84, 89, 90, 91, 92}
GAMBIT_MODES = {63, 75}
ENDGAME_MODES = {4, 82}  # raid, dungeon: content built for a pre-made fireteam

PLATFORMS = {1: "Xbox", 2: "PlayStation", 3: "Steam", 5: "Stadia", 6: "Epic"}


@dataclass
class Tables:
    run: Path
    t_end: pd.Timestamp
    recruits: pd.DataFrame
    status: pd.DataFrame
    history: pd.DataFrame
    pre_history: pd.DataFrame
    early_plan: pd.DataFrame
    entries: pd.DataFrame
    players: pd.DataFrame = None
    weekly: pd.DataFrame = None
    checks: list = field(default_factory=list)

    def check(self, area, name, result, status="pass", note=""):
        self.checks.append(dict(area=area, check=name, result=result, status=status, note=note))

    def checks_df(self):
        return pd.DataFrame(self.checks)


def _read_history_jsonl(path):
    status, acts = [], []
    with gzip.open(path, "rt") as fh:
        for line in fh:
            d = json.loads(line)
            status.append({"player_id": d["player_id"], **d["status"], "n_raw": len(d["acts"])})
            acts += [{"player_id": d["player_id"], **a} for a in d["acts"]]
    acts = pd.DataFrame(acts)
    acts["period"] = pd.to_datetime(acts["period"], utc=True)
    return pd.DataFrame(status), acts


def build(run="data/v2") -> Tables:
    run = Path(run)
    manifest = json.loads((run / "manifest.json").read_text())
    # Observation ends when the history crawl started; anything later is dropped
    # so every player has the same cut-off.
    t_end = pd.Timestamp(manifest["started"])
    rec = pd.read_parquet(run / "recruits.parquet")
    status, raw_hist = _read_history_jsonl(run / "history.jsonl.gz")
    plan = pd.read_parquet(run / "early_sample.parquet")
    ent = pd.read_parquet(run / "pgcr_entries.parquet")

    t = Tables(run, t_end, rec, status, None, None, plan, ent)
    a = manifest["args"]
    start, end = pd.Timestamp(a["start"], tz="UTC"), pd.Timestamp(a["end"], tz="UTC")

    # ---- recruitment -----------------------------------------------------
    s1 = manifest["stage1"]
    t.check("Sampling", "Activities sampled -> players recruited",
            f"{s1['sampled']:,} -> {s1['recruited']:,}",
            "info", "skips: " + ", ".join(f"{k} {v}" for k, v in s1["skipped"].items() if v))
    dup = rec["player_id"].duplicated().sum()
    t.check("Sampling", "Duplicate players in cohort", f"{dup}", "pass" if dup == 0 else "fail")
    dupi = rec["recruit_instance_id"].duplicated().sum()
    t.check("Sampling", "Two recruits from one activity", f"{dupi}", "pass" if dupi == 0 else "fail",
            "one player per sampled activity, so recruits are not co-players by construction")
    inwin = rec["recruited_at"].between(start, end, inclusive="left").all()
    t.check("Sampling", "Recruitment time inside window",
            f"{rec['recruited_at'].min():%Y-%m-%d} .. {rec['recruited_at'].max():%Y-%m-%d}",
            "pass" if inwin else "fail")
    big = (rec["recruit_n_players"] > MAX_ENTRIES).sum()
    t.check("Sampling", f"Recruited from activities with >{MAX_ENTRIES} players", f"{big}",
            "pass" if big == 0 else "fail")
    wk = rec["week_stratum"].value_counts().sort_index()
    t.check("Sampling", "Recruits per weekly stratum (min / max)", f"{wk.min()} / {wk.max()}",
            "pass" if wk.min() >= 0.5 * wk.max() else "flag")

    # ---- history status: one row per recruit ------------------------------
    n0 = len(rec)
    m = rec.merge(status, on="player_id", how="left", validate="1:1")
    t.check("Joins", "recruits x history_status (left, 1:1)", f"{n0:,} -> {len(m):,} rows",
            "pass" if len(m) == n0 else "fail")
    miss = m["status"].isna().sum()
    t.check("Joins", "Recruits with no history call recorded", f"{miss}", "pass" if miss == 0 else "fail")
    priv = (m["status"] != "ok").sum()
    t.check("Coverage", "Private or deleted profiles (no history)", f"{priv} ({priv / n0:.1%})",
            "info", "excluded; a representativeness risk if private players churn differently")
    incomplete = ((m["status"] == "ok") & ~m["reached_since"].fillna(False)).sum()
    t.check("Coverage", "Histories that did not page back to recruitment", f"{incomplete}",
            "pass" if incomplete == 0 else "fixed",
            "excluded; paging stops at 60 pages (15,000 activities) per character, which only "
            "the very heaviest players reach")
    ok = m.loc[(m["status"] == "ok") & m["reached_since"].fillna(False),
               ["player_id", "recruit_instance_id", "recruited_at", "recruit_mode"]]
    # History only covers characters that still exist. If nothing in the
    # history is near the recruiting activity, it was played on a since-deleted
    # character and the early window cannot be trusted. (Exact instance match is
    # too strict: mode-0 activities never appear in activity history.)
    hk = raw_hist[["player_id", "instance_id", "period"]].merge(ok, on="player_id")
    exact = set(hk.loc[hk["instance_id"] == hk["recruit_instance_id"], "player_id"])
    near = set(hk.loc[(hk["period"] - hk["recruited_at"]).abs() <= pd.Timedelta(hours=24), "player_id"])
    usable = pd.Series(sorted(exact | near), dtype=object)
    lost = len(ok) - len(usable)
    t.check("Coverage", "Recruiting activity found in own history",
            f"{len(exact):,} exact, {len(near - exact):,} only nearby (24 h), {lost} neither", "info",
            f"{(ok['recruit_mode'] == 0).sum()} recruits came from mode-0 activities, which history never lists")
    t.check("Coverage", "No history near recruitment (deleted character): excluded",
            f"{lost} ({lost / max(len(ok), 1):.1%})", "fixed" if lost else "pass",
            "history covers current characters only; these players' first weeks are invisible")
    exact_ids = exact

    # ---- activity history --------------------------------------------------
    h = raw_hist.copy()
    n_raw = len(h)
    nulls = h[["player_id", "instance_id", "period", "mode"]].isna().sum().sum()
    t.check("Nulls", "Nulls in history keys (player, instance, period, mode)", f"{nulls}",
            "pass" if nulls == 0 else "fail")
    d = h.duplicated(["player_id", "instance_id"]).sum()
    h = h.drop_duplicates(["player_id", "instance_id"])
    t.check("Duplicates", "Same activity twice for a player (two characters / pages)",
            f"{d:,} of {n_raw:,} rows removed", "fixed" if d else "pass")
    n1 = len(h)
    h = h.merge(rec[["player_id", "recruited_at"]], on="player_id", how="inner", validate="m:1")
    t.check("Joins", "history x recruits (inner, many:1)", f"{n1:,} -> {len(h):,} rows",
            "pass" if len(h) == n1 else "fail", "no fan-out: each activity row keeps one recruit row")
    h = h[h["player_id"].isin(usable)]
    late = (h["period"] > t_end).sum()
    h = h[h["period"] <= t_end]
    t.check("Date grain", "Activities after the observation cut-off dropped",
            f"{late:,}", "info", f"cut-off = history crawl start {t_end:%Y-%m-%d %H:%M} UTC")
    pre = h[h["period"] < h["recruited_at"]]
    post = h[h["period"] >= h["recruited_at"]].copy()
    post["day"] = (post["period"] - post["recruited_at"]).dt.total_seconds() / 86400
    t.pre_history = pre
    t.history = post
    selfrec = post[post["player_id"].isin(exact_ids)].groupby("player_id")["day"].min()
    off = (selfrec > 1e-6).sum()
    t.check("Date grain", "History's first activity = the sampled activity's timestamp",
            f"{len(selfrec) - off:,} of {len(selfrec):,}", "pass" if off == 0 else "flag",
            "PGCR `period` and history `period` agree to the second")
    t.check("Date grain", "Grain of every timestamp",
            "activity start time (PGCR `period`), UTC", "info",
            "days = 24 h since recruitment; active day = UTC date; week = 7 days since recruitment")

    # ---- early PGCRs: co-play -------------------------------------------------
    plan = plan[plan["player_id"].isin(usable)]
    e = ent.copy()
    found = plan["instance_id"].isin(e["instance_id"]).mean()
    t.check("Joins", "Planned early PGCRs that came back", f"{found:.1%} of {len(plan):,}",
            "pass" if found > 0.95 else "flag")
    big_inst = e.loc[e["n_entries"] > MAX_ENTRIES, "instance_id"].nunique()
    big_rows = (e["n_entries"] > MAX_ENTRIES).sum()
    big_med = int(e.loc[e["n_entries"] > MAX_ENTRIES].drop_duplicates("instance_id")["n_entries"].median())         if big_inst else 0
    t.check("Duplicates", f"PGCRs with >{MAX_ENTRIES} entries (backfilled 6v6, bot or bugged)",
            f"{big_inst} PGCRs, {big_rows:,} rows excluded from co-play", "fixed" if big_inst else "pass",
            f"median {big_med} entries: mostly 6v6 matches with backfill. In the first crawl one raid "
            "checkpoint-bot PGCR alone added 2,590 'co-players'")
    e = e[e["n_entries"] <= MAX_ENTRIES]
    de = e.duplicated(["instance_id", "player_id"]).sum()
    t.check("Duplicates", "Player twice in one PGCR (rejoins)", f"{de}", "pass" if de == 0 else "fixed")
    nft = e["fireteam_id"].isna().sum()
    t.check("Nulls", "PGCR rows without fireteamId", f"{nft}", "pass" if nft == 0 else "flag")

    pe = plan.merge(e, on=["player_id", "instance_id"], how="left", validate="1:1")
    present = pe.loc[pe["instance_id"].isin(e["instance_id"]), "fireteam_id"].notna().mean()
    t.check("Joins", "Cohort player present in their own sampled PGCR", f"{present:.1%}",
            "pass" if present > 0.99 else "flag",
            "player ids are salted hashes; a mismatch would mean cross-save ids differ")
    own = pe.dropna(subset=["fireteam_id"])[["player_id", "instance_id", "fireteam_id", "period"]]
    mates = own.merge(e[["instance_id", "fireteam_id", "player_id"]].rename(columns={"player_id": "mate"}),
                      on=["instance_id", "fireteam_id"], how="inner")
    mates = mates[mates["mate"] != mates["player_id"]]
    # Fan-out check: each own row should gain exactly (its fireteam's size - 1) mate rows.
    gsize = e.groupby(["instance_id", "fireteam_id"]).size().rename("gsize")
    expect = int((own.join(gsize, on=["instance_id", "fireteam_id"])["gsize"] - 1).sum())
    t.check("Joins", "Own PGCR rows x same-fireteam rows (inner)", f"{len(own):,} -> {len(mates):,} mate rows",
            "pass" if len(mates) == expect else "fail",
            "equals the sum of (fireteam size - 1), so no fan-out; (instance, player) is unique on both sides")
    ftsize = mates.groupby(["player_id", "instance_id"]).size() + 1
    over_idx = ftsize[ftsize > MAX_FIRETEAM].index
    mates["date"] = mates["period"].dt.date
    mate_days = mates.groupby(["player_id", "mate"])["date"].nunique()
    reg = (mate_days >= REGULAR_MIN_DAYS).groupby("player_id").sum()
    # Stricter variant: same mate seen in activities starting >= 12 h apart, so one
    # evening session that crosses midnight UTC cannot count as two days.
    span = mates.groupby(["player_id", "mate"])["period"].agg(lambda s: s.max() - s.min())
    reg12 = (span >= pd.Timedelta(hours=12)).groupby("player_id").sum()
    small = mates.set_index(["player_id", "instance_id"]).drop(index=over_idx).reset_index()
    reg_small = (small.groupby(["player_id", "mate"])["date"].nunique() >= REGULAR_MIN_DAYS) \
        .groupby("player_id").sum()
    flips = int(((reg > 0) & ~(reg_small.reindex(reg.index).fillna(0) > 0)).sum())
    t.check("Joins", f"Sampled PGCRs with more than {MAX_FIRETEAM} under one fireteamId",
            f"{len(over_idx):,} of {len(ftsize):,} grouped PGCRs", "info",
            f"raids, private matches and story missions list everyone who joined the instance; "
            f"dropping them would change {flips} players' regular-fireteam flag")

    # ---- one row per player ------------------------------------------------
    early = post[post["day"] < LANDMARK_DAYS]
    g = early.groupby("player_id")
    p = pd.DataFrame({
        "n_early": g["instance_id"].nunique(),
        "early_days_active": g["period"].apply(lambda s: s.dt.date.nunique()),
        "early_hours": g["time_played_s"].sum() / 3600,
        "share_pvp": g["mode"].apply(lambda s: s.isin(PVP_MODES).mean()),
        "share_gambit": g["mode"].apply(lambda s: s.isin(GAMBIT_MODES).mean()),
        "share_endgame": g["mode"].apply(lambda s: s.isin(ENDGAME_MODES).mean()),
    })
    p = rec.set_index("player_id")[["membership_type", "recruited_at", "week_stratum",
                                    "recruit_mode", "recruit_n_players"]].join(p, how="inner")
    p = p.loc[p.index.isin(usable)]
    noact = usable.nunique() - len(p)
    t.check("Coverage", "Usable players with no listed activity after recruitment", f"{noact}",
            "pass" if noact == 0 else "info",
            "recruited from an unlisted (mode-0) activity and never seen again: day-0 churners. "
            "Excluded; they could not reach the day-14 landmark, so only the funnel's first stage "
            "is slightly flattered")
    p["platform"] = p["membership_type"].map(PLATFORMS).fillna("Other")
    pre_n = pre[pre["period"] >= pre["recruited_at"] - pd.Timedelta(days=7)].groupby("player_id").size()
    p["pre_week_acts"] = pre_n.reindex(p.index).fillna(0)

    sp = own.groupby("player_id")
    p["n_pgcr"] = sp["instance_id"].nunique().reindex(p.index).fillna(0)
    grouped = mates.groupby("player_id")["instance_id"].nunique()
    p["n_grouped"] = grouped.reindex(p.index).fillna(0)
    p["share_grouped"] = np.where(p["n_pgcr"] > 0, p["n_grouped"] / p["n_pgcr"].clip(lower=1), np.nan)
    p["n_mates"] = mates.groupby("player_id")["mate"].nunique().reindex(p.index).fillna(0)
    p["n_regular"] = reg.reindex(p.index).fillna(0)
    p["regular"] = (p["n_regular"] > 0).astype(int)
    p["regular_12h"] = (reg12.reindex(p.index).fillna(0) > 0).astype(int)
    p["top_mate_days"] = mate_days.groupby("player_id").max().reindex(p.index).fillna(0)
    # A fireteamId seen in more than one sampled instance is a standing party, not a matchmade group
    inst_per_ft = e.groupby("fireteam_id")["instance_id"].nunique()
    t.standing_party_share = float((inst_per_ft > 1).mean())
    p["pgcr_coverage"] = p["n_pgcr"] / p["n_early"]

    # Sampling weight. A random activity, then a random player in it, picks a
    # player with probability ~ sum over their activities of 1/players-in-it.
    # Estimated from the week before recruitment plus the recruiting activity.
    wk_acts = h[(h["period"] >= h["recruited_at"] - pd.Timedelta(days=7)) &
                (h["period"] <= h["recruited_at"])].copy()
    wk_acts["inv"] = 1 / wk_acts["player_count"].clip(lower=1).fillna(1)
    incl = wk_acts.groupby("player_id")["inv"].sum().reindex(p.index)
    w = 1 / incl.fillna(1)
    w = w.clip(upper=w.quantile(0.99))
    p["weight"] = w / w.mean()

    # ---- churn and survival ------------------------------------------------
    p = p.join(churn_table(post, t_end, CHURN_GAP_DAYS))
    for gap in (14, 56):
        c = churn_table(post, t_end, gap)
        p[f"churn_day_{gap}"] = c["churn_day"]
        p[f"event_{gap}"] = c["event"]
    p["landmark"] = p["churn_day"] >= LANDMARK_DAYS
    p["T"] = p["churn_day"] - LANDMARK_DAYS
    p["after_launch"] = (p["recruited_at"] >= pd.Timestamp("2024-10-08", tz="UTC")).astype(int)
    t.check("Censoring", "Players still active at the cut-off (censored, not churned)",
            f"{(p['event'] == 0).sum()} ({(p['event'] == 0).mean():.1%})", "fixed",
            "the first version scored them by days-to-last-activity, as if they had left")
    t.check("Censoring", f"Churned inside the {LANDMARK_DAYS}-day measurement window",
            f"{(~p['landmark']).sum()}", "info",
            "left out of the survival models (landmark), kept in the funnel")
    t.players = p
    t.weekly = weekly_activity(post, t_end)
    return t


def churn_table(post, t_end, gap_days):
    """Per player: day churn started (first >= gap_days stretch without play), event flag.

    Churn time is the last activity before the gap. With no such gap the player
    is censored at their last activity: a gap could still begin there.
    """
    out = {}
    end_day = None
    for pid, g in post.groupby("player_id"):
        days = np.sort(g["day"].to_numpy())
        rec_at = g["recruited_at"].iloc[0]
        end_day = (t_end - rec_at).total_seconds() / 86400
        nxt = np.append(days[1:], end_day)
        gaps = nxt - days
        hit = np.flatnonzero(gaps >= gap_days)
        if len(hit):
            i = hit[0]
            returned = i < len(days) - 1
            out[pid] = (days[i], 1, returned, days[-1], end_day)
        else:
            out[pid] = (days[-1], 0, False, days[-1], end_day)
    return pd.DataFrame.from_dict(out, orient="index",
                                  columns=["churn_day", "event", "returned", "last_day", "followup_days"])


def weekly_activity(post, t_end):
    """player x week-since-recruitment activity flags, only for fully observed weeks."""
    w = post.assign(week=(post["day"] // 7).astype(int))
    act = w.groupby(["player_id", "week"]).size().rename("n").reset_index()
    obs = post.groupby("player_id")["recruited_at"].first()
    max_week = ((t_end - obs).dt.total_seconds() / 86400 // 7 - 1).astype(int)
    return act, max_week
