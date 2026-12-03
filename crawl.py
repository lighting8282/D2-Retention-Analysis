"""
Crawl Destiny 2 PGCRs and build the player-retention dataset.

Three stages, run from the project folder with the venv active:

  1. recruit a cohort from RANDOMLY sampled activities (one player each)
  2. pull activity history for those players  -> retention outcomes
  3. pull PGCRs for each player's first N days -> co-play / fireteam structure

    python crawl.py --start 2024-09-01 --end 2024-09-30 --per-week 400 --max-players 5000

Writes:
    data/raw/pgcrs.jsonl.gz         every PGCR response, untouched
    data/pgcr_entries.parquet       co-play rows (early window)
    data/activity_history.parquet   every activity per cohort player
    data/cohort.parquet             one row per player, with days_retained
"""

import argparse
import random
import gzip
import hashlib
import json
import os
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv())

BASE = "https://www.bungie.net/Platform"
STATS = "https://stats.bungie.net/Platform"  # Bungie asks that PGCRs go here

SESSION = requests.Session()
SESSION.headers.update({"X-API-Key": os.environ["BUNGIE_API_KEY"]})

SALT = os.environ.get("HASH_SALT")
if not SALT:
    raise SystemExit("Add a line like  HASH_SALT=some-long-random-string  to your .env")

RAW = Path("data/raw/pgcrs.jsonl.gz")
OUT = Path("data/pgcr_entries.parquet")

RATE = 12.0  # requests per second; Bungie tolerates ~25, stay well under
_last = [0.0]


# --------------------------------------------------------------------------
# transport
# --------------------------------------------------------------------------

def _throttle():
    gap = 1.0 / RATE
    wait = _last[0] + gap - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.monotonic()


def bungie_get(path, host=BASE, tries=5, **params):
    """GET a Bungie endpoint and return Response, or None if the call is a dead end.

    Bungie answers logical failures with HTTP 200 and an ErrorCode in the body,
    so checking the status code alone is not enough.
    """
    for attempt in range(tries):
        _throttle()
        try:
            r = SESSION.get(f"{host}{path}", params=params, timeout=30)
        except requests.RequestException:
            time.sleep(2 ** attempt)
            continue

        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(2 ** attempt)
            continue

        try:
            payload = r.json()
        except ValueError:
            time.sleep(2 ** attempt)
            continue

        code = payload.get("ErrorCode")
        if code == 1:
            return payload["Response"]
        if code in (51, 52):  # throttled
            time.sleep(2 ** attempt + 1)
            continue
        # privacy restrictions, deleted accounts, missing PGCRs: not retryable
        return None
    return None


def hash_id(membership_id):
    return hashlib.sha256(f"{SALT}{membership_id}".encode()).hexdigest()[:16]


# --------------------------------------------------------------------------
# the ID chain:  name -> membership -> characters -> instance ids -> PGCR
# --------------------------------------------------------------------------

def find_player(bungie_name):
    """'Guardian#1234' -> (membership_type, membership_id)"""
    name, _, code = bungie_name.rpartition("#")
    if not code.isdigit():
        raise SystemExit(f"Bungie name must look like Guardian#1234, got {bungie_name!r}")

    _throttle()
    r = SESSION.post(
        f"{BASE}/Destiny2/SearchDestinyPlayerByBungieName/-1/",
        json={"displayName": name, "displayNameCode": int(code)},
        timeout=30,
    )
    hits = r.json().get("Response") or []
    if not hits:
        raise SystemExit(f"No Destiny profile found for {bungie_name}")
    best = hits[0]
    return effective_type(best), best["membershipId"]


def effective_type(user_info):
    """Cross Save means one human has several platform ids; one of them is canonical."""
    override = user_info.get("crossSaveOverride") or 0
    return override if override else user_info["membershipType"]


def character_ids(membership_type, membership_id):
    r = bungie_get(
        f"/Destiny2/{membership_type}/Profile/{membership_id}/", components="200"
    )
    if not r or "characters" not in r:
        return []  # private profile
    return list(r["characters"]["data"].keys())


def instance_ids(membership_type, membership_id, pages=2):
    """Recent activity instance ids across all of a player's characters."""
    found = []
    for char_id in character_ids(membership_type, membership_id):
        for page in range(pages):
            r = bungie_get(
                f"/Destiny2/{membership_type}/Account/{membership_id}"
                f"/Character/{char_id}/Stats/Activities/",
                count=250,
                page=page,
                mode=0,
            )
            acts = (r or {}).get("activities")
            if not acts:
                break
            found += [a["activityDetails"]["instanceId"] for a in acts]
    return found


# --------------------------------------------------------------------------
# sampling: instance ids are dense and strictly ordered by time, so a random
# id inside a range is a random activity inside the matching time window.
# --------------------------------------------------------------------------

ID_LO = 14_000_000_000   # wide bracket known to contain valid ids
ID_HI = 17_500_000_000


def period_of(instance_id):
    r = bungie_get(f"/Destiny2/Stats/PostGameCarnageReport/{instance_id}/", host=STATS)
    return pd.Timestamp(r["period"]) if r else None


def id_at_date(target, lo=ID_LO, hi=ID_HI, max_probes=24):
    """Binary search the instance-id space for the id closest to `target` (UTC)."""
    target = pd.Timestamp(target)
    target = (
        target.tz_localize("UTC") if target.tzinfo is None else target.tz_convert("UTC")
    )
    best = None
    for _ in range(max_probes):
        if hi - lo < 2:
            break
        mid = (lo + hi) // 2
        p = period_of(mid)
        if p is None:          # id not issued yet -> we are above the live range
            hi = mid
            continue
        best = mid
        if p < target:
            lo = mid
        else:
            hi = mid
    return best


def sample_instances(start, end, per_week, seed=0):
    """Random instance ids spread evenly over [start, end], stratified by week."""
    rng = random.Random(seed)
    weeks = pd.date_range(start, end, freq="7D", tz="UTC")
    print(f"locating id range for {len(weeks)} weekly strata...")

    bounds = []
    for wk in weeks:
        iid = id_at_date(wk)
        bounds.append(iid)
        print(f"  {wk.date()} -> {iid}")

    picks = []
    for a, b in zip(bounds, bounds[1:]):
        if a and b and b > a:
            picks += [rng.randint(a, b) for _ in range(per_week)]
    rng.shuffle(picks)
    return picks


def pgcr_rows(instance_id, raw_fh):
    """One PGCR -> one tidy row per player in it. Also archives the raw response."""
    r = bungie_get(
        f"/Destiny2/Stats/PostGameCarnageReport/{instance_id}/", host=STATS
    )
    if not r:
        return [], []

    raw_fh.write(json.dumps({"instanceId": instance_id, "r": r}) + "\n")

    rows, players = [], []
    for e in r["entries"]:
        info = e["player"]["destinyUserInfo"]
        mid = info.get("membershipId")
        if not mid:
            continue
        players.append((effective_type(info), mid))
        rows.append(
            {
                "instance_id": str(instance_id),
                "period": r["period"],
                "activity_hash": r["activityDetails"]["referenceId"],
                "mode": r["activityDetails"].get("mode"),
                "player_id": hash_id(mid),
                "membership_type": effective_type(info),
                "completed": e["values"]["completed"]["basic"]["value"],
                "time_played_s": e["values"]
                .get("timePlayedSeconds", {})
                .get("basic", {})
                .get("value"),
            }
        )
    return rows, players


# --------------------------------------------------------------------------

def already_seen():
    if not RAW.exists():
        return set()
    seen = set()
    with gzip.open(RAW, "rt") as fh:
        for line in fh:
            try:
                seen.add(str(json.loads(line)["instanceId"]))
            except Exception:
                pass
    return seen


def activity_history(membership_type, membership_id, pages=8, since=None):
    """Every recent activity for a player: instance id, timestamp, mode.

    One request returns up to 250 activities, so this is far cheaper than PGCRs.
    Retention outcomes come from here; PGCRs are only needed to see who they
    played *with*.
    """
    out = []
    for char_id in character_ids(membership_type, membership_id):
        for page in range(pages):
            r = bungie_get(
                f"/Destiny2/{membership_type}/Account/{membership_id}"
                f"/Character/{char_id}/Stats/Activities/",
                count=250,
                page=page,
                mode=0,
            )
            acts = (r or {}).get("activities")
            if not acts:
                break
            oldest = None
            for a in acts:
                p = pd.Timestamp(a["period"])
                oldest = p
                out.append(
                    {
                        "instance_id": str(a["activityDetails"]["instanceId"]),
                        "period": p,
                        "mode": a["activityDetails"].get("mode"),
                    }
                )
            if since is not None and oldest is not None and oldest < since:
                break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True, help="recruitment window start, e.g. 2024-09-01")
    ap.add_argument("--end", required=True, help="recruitment window end, e.g. 2024-09-15")
    ap.add_argument("--per-week", type=int, default=60, help="activities sampled per week")
    ap.add_argument("--early-days", type=int, default=14, help="window for measuring fireteams")
    ap.add_argument("--max-players", type=int, default=500)
    ap.add_argument("--seed", type=int, default=0, help="rng seed, for reproducible sampling")
    args = ap.parse_args()

    RAW.parent.mkdir(parents=True, exist_ok=True)
    seen = already_seen()
    print(f"{len(seen)} PGCRs already on disk\n")

    # ---- stage 1 ---------------------------------------------------------
    # Recruit the cohort from RANDOM activities, not from anyone's friends.
    # This is what keeps the sample from being selected on co-play.
    picks = sample_instances(args.start, args.end, args.per_week, seed=args.seed)
    print(f"\nstage 1: fetching {len(picks)} randomly sampled activities")

    # cohort[player] = (membership_type, recruited_at). The recruitment timestamp
    # is the anchor for everything downstream: fireteam behaviour is measured in
    # the days AFTER it, retention in the weeks after that.
    #
    # Exactly ONE player is taken per sampled activity. Taking all of them would
    # put known co-players into the cohort by construction, which is a quieter
    # version of the snowball bias this sampling design exists to avoid.
    rng = random.Random(args.seed)
    cohort = {}
    with gzip.open(RAW, "at") as raw_fh:
        for n, iid in enumerate(picks, 1):
            if str(iid) not in seen:
                new_rows, players = pgcr_rows(iid, raw_fh)
                seen.add(str(iid))
                recruited_at = pd.Timestamp(new_rows[0]["period"]) if new_rows else None
                if players:
                    p_type, p_id = rng.choice(players)
                    if p_id not in cohort:
                        cohort[p_id] = (p_type, recruited_at)
            if len(cohort) >= args.max_players:
                break
            if n % 100 == 0:
                print(f"  {n}/{len(picks)} activities, {len(cohort)} players recruited")

    print(f"  cohort: {len(cohort)} players")
    if not cohort:
        print("no players recruited")
        return

    # ---- stage 2 ---------------------------------------------------------
    # Retention outcomes, straight from activity history (cheap).
    print(f"\nstage 2: activity history for {len(cohort)} players")
    hist, recruit = [], {}
    for n, (p_id, (p_type, recruited_at)) in enumerate(cohort.items(), 1):
        pid = hash_id(p_id)
        recruit[pid] = recruited_at
        # stop paging once we are a week before recruitment - older history is
        # not part of this study and costs requests
        since = recruited_at - pd.Timedelta(days=7) if recruited_at is not None else None
        for a in activity_history(p_type, p_id, since=since):
            hist.append({"player_id": pid, **a})
        if n % 25 == 0:
            print(f"  {n}/{len(cohort)} players, {len(hist)} activities")

    df_hist = pd.DataFrame(hist)
    if df_hist.empty:
        print("  no history retrieved (profiles may be private)")
        return
    df_hist = df_hist.drop_duplicates(subset=["player_id", "instance_id"])
    df_hist["recruited_at"] = df_hist["player_id"].map(recruit)
    # keep only what happened at or after recruitment
    df_hist = df_hist[df_hist["period"] >= df_hist["recruited_at"]]
    df_hist.to_parquet(Path("data/activity_history.parquet"), index=False)

    last_seen = df_hist.groupby("player_id")["period"].max().rename("last_seen")
    n_acts = df_hist.groupby("player_id")["instance_id"].count().rename("n_activities")
    df_cohort = pd.concat([last_seen, n_acts], axis=1).reset_index()
    df_cohort["recruited_at"] = df_cohort["player_id"].map(recruit)
    df_cohort["days_retained"] = (
        df_cohort["last_seen"] - df_cohort["recruited_at"]
    ).dt.total_seconds() / 86400
    df_cohort.to_parquet(Path("data/cohort.parquet"), index=False)

    # ---- stage 3 ---------------------------------------------------------
    # Co-play, but ONLY for each player's first `early-days` of activity.
    # The predictor is measured early; the outcome is measured later.
    print(f"\nstage 3: co-play PGCRs for the first {args.early_days} days per player")
    cutoff = df_cohort.set_index("player_id")["recruited_at"] + pd.Timedelta(
        days=args.early_days
    )
    early = df_hist.join(cutoff.rename("cutoff"), on="player_id")
    early = early[early["period"] <= early["cutoff"]]
    targets = [i for i in early["instance_id"].unique() if i not in seen]
    print(f"  {len(targets)} early activities to fetch")

    rows = []
    with gzip.open(RAW, "at") as raw_fh:
        for n, iid in enumerate(targets, 1):
            new_rows, _ = pgcr_rows(iid, raw_fh)
            seen.add(str(iid))
            rows += new_rows
            if n % 200 == 0:
                print(f"  {n}/{len(targets)} PGCRs, {len(rows)} rows")

    df_d2 = pd.DataFrame(rows)
    if df_d2.empty:
        print("no co-play rows collected")
        return
    df_d2["period"] = pd.to_datetime(df_d2["period"], utc=True)
    if OUT.exists():
        df_d2 = pd.concat([pd.read_parquet(OUT), df_d2], ignore_index=True)
    df_d2 = df_d2.drop_duplicates(subset=["instance_id", "player_id"])
    df_d2.to_parquet(OUT, index=False)

    print(f"\ndone")
    print(f"  {OUT}                      {len(df_d2):>8} co-play rows")
    print(f"  data/activity_history.parquet  {len(df_hist):>8} activities")
    print(f"  data/cohort.parquet            {len(df_cohort):>8} players")
    print(f"  window {df_hist['period'].min()} .. {df_hist['period'].max()}")


if __name__ == "__main__":
    main()
