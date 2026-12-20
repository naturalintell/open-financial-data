"""Fetch fred: FRED (St. Louis Fed) series metadata and observations through the official API.

Needs a free FRED API key (instant). API limit: 120 requests/minute (this fetcher paces at ~100).

Phase 1  walk the category tree (fred/category/children from category 0) and list the series in every category
         (fred/category/series, 1000 per page, by popularity) -> series/metadata.jsonl (id, title, units, frequency,
         seasonal adjustment, observation range, popularity, notes)
Phase 2  fred/series/observations for each series -> observations/<id>.json, stored compactly as
         {"series_id", "count", "obs": [[date, value], ...]} (the realtime fields are constant for FRED)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N series found walking the tree (roughly the most popular macro categories first),
                with their full observation history
  limit=None -> every series in every category, resumable (existing observation files are skipped)
"""

import json
import time
from pathlib import Path

from ofd import config, http

API = "https://api.stlouisfed.org/fred/"
HOW = (
    "Free key: sign in or create a free account at https://fredaccount.stlouisfed.org/apikeys , click Request API Key, "
    "and add FRED_API_KEY=<32-character key> to .env"
)
PAUSE = 0.6  # 100 requests/minute, under the 120 limit


def call(key, path, **params):
    params.update({"api_key": key, "file_type": "json"})
    time.sleep(PAUSE)
    return http.get_json(API + path, params=params, timeout=120)


def walk_series(key, limit=None):
    """Yield series metadata dicts, breadth first over the category tree, each series once."""
    seen, queue = set(), [0]
    while queue:
        cat = queue.pop(0)
        offset = 0
        while True:
            page = call(key, "category/series", category_id=cat, limit=1000, offset=offset, order_by="popularity", sort_order="desc")
            rows = page.get("seriess", [])
            for s in rows:
                if s["id"] not in seen:
                    seen.add(s["id"])
                    yield s
                    if limit is not None and len(seen) >= limit:
                        return
            offset += len(rows)
            if not rows or offset >= int(page.get("count", 0)):
                break
        queue.extend(c["id"] for c in call(key, "category/children", category_id=cat).get("categories", []))


def observations(key, series_id):
    out, offset = [], 0
    while True:
        page = call(key, "series/observations", series_id=series_id, limit=100000, offset=offset)
        rows = page.get("observations", [])
        out.extend([o["date"], o["value"]] for o in rows)
        offset += len(rows)
        if not rows or offset >= int(page.get("count", 0)):
            return out


def fetch(out_dir, limit=None):
    key = config.require("FRED_API_KEY", HOW)
    out_dir = Path(out_dir)
    (out_dir / "series").mkdir(parents=True, exist_ok=True)
    (out_dir / "observations").mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "series" / "metadata.jsonl"
    n = obs_rows = 0
    files = [str(meta_path)]
    # resume: a series is complete once its observation file exists; metadata is written after the observations,
    # so a crash never leaves a series with metadata but no data.
    with open(meta_path, "a" if limit is None else "w", encoding="utf-8") as meta:
        for s in walk_series(key, limit):
            dest = out_dir / "observations" / (s["id"] + ".json")
            if dest.exists() and limit is None:
                continue
            obs = observations(key, s["id"])
            dest.write_text(json.dumps({"series_id": s["id"], "count": len(obs), "obs": obs}), encoding="utf-8")
            meta.write(json.dumps(s, ensure_ascii=False) + "\n")
            meta.flush()
            obs_rows += len(obs)
            files.append(str(dest))
            n += 1
    return {"files": files[:30], "records": obs_rows, "notes": "%d series, %d observations" % (n, obs_rows)}
