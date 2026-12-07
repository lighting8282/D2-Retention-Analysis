"""
Crawl Destiny 2 PGCRs and build the player-retention dataset.

Three stages, run from the project folder with the venv active:

  1. recruit a cohort from RANDOMLY sampled activities (one player each)
  2. pull activity history for those players  -> retention outcomes
  3. pull PGCRs for a sample of each player's first N days -> fireteam structure

    python crawl.py --start 2024-09-02 --end 2024-10-28 --per-week 300 --max-players 1000

Writes (under --out, default data/):
    raw/pgcrs.jsonl.gz        every PGCR response, untouched (shared across runs)
    recruits.parquet          one row per recruited player + how they were sampled
    history.jsonl.gz          per-player activity history, checkpointed (resumable)
    activity_history.parquet  every activity per cohort player, from recruitment on
    history_status.parquet    per player: ok / private, and whether paging reached recruitment
    early_sample.parquet      which early activities were chosen for PGCR lookup
    pgcr_entries.parquet      one row per (PGCR, player) for the sampled early PGCRs
    manifest.json             run arguments, id bounds and counts

Fixes over the first version (see the report's Validation section):
  * recruitment also uses PGCRs already in the archive; before, a re-run skipped
    them, so 840 sampled PGCRs produced only 14 recruits
  * recruits must fall inside [start, end); old archived PGCRs from other runs
    (2017-2025) can no longer leak in
  * PGCRs with more than 12 entries (raid checkpoint-bot instances, up to 3,576
    "players") are not used for recruitment
  * activity-history paging is no longer capped at 8 pages, which cut off the
    early window for heavy players; completeness is recorded per player
  * PGCR rows keep fireteamId and team, so co-play can mean same fireteam
    rather than everyone in the match (opponents included)
  * the binary search for weekly id bounds no longer treats one missing PGCR
    as the end of the live id range, and its result is checked
"""

import argparse
import gzip
import hashlib
import json
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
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

RATE = 12.0  # requests per second; Bungie tolerates ~25, stay well under
MAX_RECRUIT_ENTRIES = 12  # largest legitimate D2 activity is 6v6
WORKERS = 8  # concurrent requests; the shared throttle still caps the total rate
_last = [0.0]
N_REQ = [0]
_LOCK = threading.Lock()


# --------------------------------------------------------------------------
# transport
# --------------------------------------------------------------------------

def _throttle():
    """Reserve the next request slot. Thread-safe: the total rate stays <= RATE."""
    with _LOCK:
        slot = max(time.monotonic(), _last[0] + 1.0 / RATE)
        _last[0] = slot
        N_REQ[0] += 1
    wait = slot - time.monotonic()
    if wait > 0:
        time.sleep(wait)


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


def effective_type(user_info):
    """Cross Save means one human has several platform ids; one of them is canonical."""
    override = user_info.get("crossSaveOverride") or 0
    return override if override else user_info["membershipType"]


def character_ids(membership_type, membership_id):
    r = bungie_get(
        f"/Destiny2/{membership_type}/Profile/{membership_id}/", components="200"
    )
    if not r or "characters" not in r:
        return None  # private or deleted profile
    return list(r["characters"]["data"].keys())


# --------------------------------------------------------------------------
# sampling: instance ids increase with time, so a random id inside a range is
# a random activity inside the matching time window.
# --------------------------------------------------------------------------

ID_LO = 14_000_000_000   # wide bracket known to contain valid ids
ID_HI = 17_500_000_000


def fetch_pgcr(instance_id):
    return bungie_get(f"/Destiny2/Stats/PostGameCarnageReport/{instance_id}/", host=STATS)


def period_near(instance_id, spread=8):
    """Period of the first PGCR found at or just above instance_id.

    A single missing PGCR (private or deleted activity) is not proof that the id
    was never issued, so look at a few neighbours before giving up.
    """
    for k in range(spread):
        r = fetch_pgcr(instance_id + k * 997)
        if r:
            return pd.Timestamp(r["period"])
    return None


def id_at_date(target, lo=ID_LO, hi=ID_HI, max_probes=34):
    """Binary search the instance-id space for the id closest to `target` (UTC)."""
    target = pd.Timestamp(target)
    target = target.tz_localize("UTC") if target.tzinfo is None else target.tz_convert("UTC")
    best, best_p = None, None
    for _ in range(max_probes):
        if hi - lo < 1000:
            break
        mid = (lo + hi) // 2
        p = period_near(mid)
        if p is None:          # nothing issued around here -> above the live range
            hi = mid
            continue
        best, best_p = mid, p
        if p < target:
            lo = mid
        else:
            hi = mid
    if best_p is None or abs(best_p - target) > pd.Timedelta(days=1):
        raise SystemExit(f"id search for {target} landed on {best_p}; widen ID_LO/ID_HI")
    return best


def sample_instances(start, end, per_week, seed=0):
    """Random instance ids spread evenly over [start, end), stratified by week."""
    rng = random.Random(seed)
    weeks = pd.date_range(start, end, freq="7D", tz="UTC")
    print(f"locating id range for {len(weeks)} weekly strata...")

    bounds = []
    for wk in weeks:
        iid = id_at_date(wk)
        bounds.append(iid)
        print(f"  {wk.date()} -> {iid}")
    if any(b2 <= b1 for b1, b2 in zip(bounds, bounds[1:])):
        raise SystemExit(f"weekly id bounds are not increasing: {bounds}")

    picks = []
    for w, (a, b) in enumerate(zip(bounds, bounds[1:])):
        picks += [(rng.randint(a, b), w) for _ in range(per_week)]
    rng.shuffle(picks)
    return picks, dict(zip([str(w.date()) for w in weeks], bounds))


def entry_rows(instance_id, r):
    """One PGCR response -> one tidy row per player entry."""
    rows = []
    for e in r["entries"]:
        info = e["player"]["destinyUserInfo"]
        mid = info.get("membershipId")
        if not mid:
            continue
        v = e.get("values", {})

        def val(k):
            return v.get(k, {}).get("basic", {}).get("value")

        rows.append(
            {
                "instance_id": str(instance_id),
                "period": r["period"],
                "activity_hash": r["activityDetails"]["referenceId"],
                "mode": r["activityDetails"].get("mode"),
                "is_private": r["activityDetails"].get("isPrivate"),
                "n_entries": len(r["entries"]),
                "player_id": hash_id(mid),
                "membership_type": effective_type(info),
                # a random 64-bit id the API sends as a double: keep it as text
                "fireteam_id": None if val("fireteamId") is None else str(int(val("fireteamId"))),
                "team": val("team"),
                "standing": e.get("standing"),
                "completed": val("completed"),
                "time_played_s": val("timePlayedSeconds"),
                "_mid": mid,  # dropped before anything is written
            }
        )
    return rows


def load_archive(ids=None):
    """instance_id -> PGCR response, from the raw archive (optionally only `ids`)."""
    out = {}
    if not RAW.exists():
        return out
    with gzip.open(RAW, "rt") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            k = str(d["instanceId"])
            if ids is None or k in ids:
                out[k] = d["r"]
    return out


def archived_ids():
    return set(load_archive().keys())


def get_pgcr(instance_id, archive, raw_fh):
    """PGCR from the archive if we have it, else from the API (and archive it)."""
    k = str(instance_id)
    if k in archive:
        return archive[k]
    r = fetch_pgcr(instance_id)
    if r:
        raw_fh.write(json.dumps({"instanceId": instance_id, "r": r}) + "\n")
        archive[k] = r
    return r


# --------------------------------------------------------------------------

def activity_history(membership_type, membership_id, since, max_pages=60):
    """Every activity on every current character back to `since`.

    Returns (rows, status) where status says whether paging reached `since`.
    """
    chars = character_ids(membership_type, membership_id)
    if chars is None:
        return [], {"status": "private_or_missing", "n_characters": 0, "reached_since": False}
    out, reached = [], True
    for char_id in chars:
        char_reached = False
        for page in range(max_pages):
            r = bungie_get(
                f"/Destiny2/{membership_type}/Account/{membership_id}"
                f"/Character/{char_id}/Stats/Activities/",
                count=250,
                page=page,
                mode=0,
            )
            acts = (r or {}).get("activities")
            if not acts:
                char_reached = True  # ran out of history: nothing older exists
                break
            oldest = None
            for a in acts:
                p = pd.Timestamp(a["period"])
                oldest = p
                v = a.get("values", {})
                out.append(
                    {
                        "instance_id": str(a["activityDetails"]["instanceId"]),
                        "character_id": str(char_id),
                        "period": p,
                        "mode": a["activityDetails"].get("mode"),
                        "is_private": a["activityDetails"].get("isPrivate"),
                        "player_count": v.get("playerCount", {}).get("basic", {}).get("value"),
                        "completed": v.get("completed", {}).get("basic", {}).get("value"),
                        "time_played_s": v.get("timePlayedSeconds", {}).get("basic", {}).get("value"),
                    }
                )
            if oldest is not None and oldest < since:
                char_reached = True
                break
        reached = reached and char_reached
    return out, {"status": "ok", "n_characters": len(chars), "reached_since": reached}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True, help="recruitment window start, e.g. 2024-09-02")
    ap.add_argument("--end", required=True, help="recruitment window end (exclusive)")
    ap.add_argument("--per-week", type=int, default=60, help="activities sampled per week")
    ap.add_argument("--early-days", type=int, default=14, help="window for measuring fireteams")
    ap.add_argument("--early-pgcrs", type=int, default=40,
                    help="max early activities per player to fetch PGCRs for (random sample)")
    ap.add_argument("--max-players", type=int, default=500)
    ap.add_argument("--seed", type=int, default=0, help="rng seed, for reproducible sampling")
    ap.add_argument("--out", default="data/v2", help="output folder for this run's tables")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    RAW.parent.mkdir(parents=True, exist_ok=True)
    start = pd.Timestamp(args.start, tz="UTC")
    end = pd.Timestamp(args.end, tz="UTC")
    manifest = {"args": vars(args), "started": pd.Timestamp.now(tz="UTC").isoformat()}

    # ---- stage 1 ---------------------------------------------------------
    # Recruit from RANDOM activities, one player per activity, so the sample is
    # not selected on co-play.
    picks, bounds = sample_instances(start, end, args.per_week, seed=args.seed)
    manifest["week_bounds"] = bounds
    archive = load_archive()
    print(f"\nstage 1: {len(picks)} sampled activities ({len(archive)} PGCRs already archived)")

    rng = random.Random(args.seed)
    cohort, recruits = {}, []
    skipped = {"missing": 0, "outside_window": 0, "too_big": 0, "no_players": 0, "repeat_player": 0}
    with gzip.open(RAW, "at") as raw_fh:
        for n, (iid, week) in enumerate(picks, 1):
            r = get_pgcr(iid, archive, raw_fh)
            if not r:
                skipped["missing"] += 1
                continue
            period = pd.Timestamp(r["period"])
            if not (start <= period < end):
                skipped["outside_window"] += 1
                continue
            rows = entry_rows(iid, r)
            if len(r["entries"]) > MAX_RECRUIT_ENTRIES:
                skipped["too_big"] += 1
                continue
            if not rows:
                skipped["no_players"] += 1
                continue
            pick = rng.choice(rows)
            if pick["_mid"] in cohort:
                skipped["repeat_player"] += 1
                continue
            cohort[pick["_mid"]] = (pick["membership_type"], period)
            recruits.append(
                {
                    "player_id": pick["player_id"],
                    "membership_type": pick["membership_type"],
                    "recruited_at": period,
                    "recruit_instance_id": str(iid),
                    "recruit_mode": r["activityDetails"].get("mode"),
                    "recruit_n_players": len(rows),
                    "week_stratum": week,
                }
            )
            if len(cohort) >= args.max_players:
                break
            if n % 100 == 0:
                print(f"  {n}/{len(picks)} activities, {len(cohort)} recruited, {N_REQ[0]} requests")

    manifest["stage1"] = {"sampled": n, "recruited": len(cohort), "skipped": skipped}
    print(f"  cohort: {len(cohort)} players; skipped {skipped}")
    df_rec = pd.DataFrame(recruits)
    df_rec.to_parquet(out / "recruits.parquet", index=False)
    if not cohort:
        return

    # ---- stage 2 ---------------------------------------------------------
    # Retention outcomes from activity history (cheap: 250 activities a call).
    # Checkpointed per player so an interrupted run resumes.
    hist_path = out / "history.jsonl.gz"
    done = set()
    if hist_path.exists():
        with gzip.open(hist_path, "rt") as fh:
            done = {json.loads(line)["player_id"] for line in fh}
    todo = [(m, t, ra) for m, (t, ra) in cohort.items() if hash_id(m) not in done]
    print(f"\nstage 2: activity history for {len(todo)} players ({len(done)} done earlier)")
    def one_history(item):
        mid, p_type, recruited_at = item
        acts, status = activity_history(p_type, mid, since=recruited_at - pd.Timedelta(days=7))
        for a in acts:
            a["period"] = a["period"].isoformat()
        return {"player_id": hash_id(mid), "status": status, "acts": acts}

    with gzip.open(hist_path, "at") as fh, ThreadPoolExecutor(WORKERS) as pool:
        for n, rec in enumerate(pool.map(one_history, todo), 1):
            fh.write(json.dumps(rec) + "\n")  # only the main thread writes
            if n % 25 == 0:
                fh.flush()
                print(f"  {n}/{len(todo)} players, {N_REQ[0]} requests")

    hist, status = [], []
    with gzip.open(hist_path, "rt") as fh:
        for line in fh:
            d = json.loads(line)
            status.append({"player_id": d["player_id"], **d["status"], "n_raw": len(d["acts"])})
            hist += [{"player_id": d["player_id"], **a} for a in d["acts"]]
    df_status = pd.DataFrame(status)
    df_hist = pd.DataFrame(hist)
    df_hist["period"] = pd.to_datetime(df_hist["period"], utc=True)
    # the same activity can appear twice if a player swapped characters mid-run
    df_hist = df_hist.drop_duplicates(subset=["player_id", "instance_id"])
    df_hist = df_hist.merge(df_rec[["player_id", "recruited_at"]], on="player_id", how="inner")
    df_hist = df_hist[df_hist["period"] >= df_hist["recruited_at"]]
    df_hist.to_parquet(out / "activity_history.parquet", index=False)
    df_status.to_parquet(out / "history_status.parquet", index=False)
    manifest["stage2"] = {
        "players": len(df_status),
        "status": df_status["status"].value_counts().to_dict(),
        "reached_since": int(df_status["reached_since"].sum()),
        "activities": len(df_hist),
    }

    # ---- stage 3 ---------------------------------------------------------
    # Fireteam structure from PGCRs, ONLY for each player's first `early-days`.
    # The predictor is measured early; the outcome later. To bound the request
    # count, at most `early-pgcrs` early activities per player are sampled.
    early = df_hist[df_hist["period"] < df_hist["recruited_at"] + pd.Timedelta(days=args.early_days)]
    rng = random.Random(args.seed + 1)
    plan = []
    for pid, g in early.groupby("player_id"):
        ids = sorted(g["instance_id"].unique())
        chosen = ids if len(ids) <= args.early_pgcrs else rng.sample(ids, args.early_pgcrs)
        plan += [{"player_id": pid, "instance_id": i, "n_early": len(ids)} for i in chosen]
    df_plan = pd.DataFrame(plan)
    df_plan.to_parquet(out / "early_sample.parquet", index=False)
    targets = sorted(set(df_plan["instance_id"]))
    need = [i for i in targets if i not in archive]
    print(f"\nstage 3: {len(targets)} early PGCRs, {len(need)} to fetch")

    rows = [row for i in targets if i in archive for row in entry_rows(i, archive[i])]
    with gzip.open(RAW, "at") as raw_fh, ThreadPoolExecutor(WORKERS) as pool:
        for n, (iid, r) in enumerate(zip(need, pool.map(lambda i: fetch_pgcr(int(i)), need)), 1):
            if r:
                raw_fh.write(json.dumps({"instanceId": int(iid), "r": r}) + "\n")
                rows += entry_rows(iid, r)
            if n % 200 == 0:
                raw_fh.flush()
                print(f"  {n}/{len(need)} PGCRs fetched, {N_REQ[0]} requests")

    df_e = pd.DataFrame(rows).drop(columns="_mid")
    df_e["period"] = pd.to_datetime(df_e["period"], utc=True)
    df_e = df_e.drop_duplicates(subset=["instance_id", "player_id"])
    df_e.to_parquet(out / "pgcr_entries.parquet", index=False)
    manifest["stage3"] = {"planned": len(df_plan), "pgcrs": len(targets),
                          "found": int(df_e["instance_id"].nunique()), "rows": len(df_e)}
    manifest["requests"] = N_REQ[0]
    manifest["finished"] = pd.Timestamp.now(tz="UTC").isoformat()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))

    print("\ndone")
    print(json.dumps({k: manifest[k] for k in ("stage1", "stage2", "stage3", "requests")},
                     indent=2, default=str))


if __name__ == "__main__":
    main()
