"""Fetch alfred: ALFRED (Archival FRED) every historical vintage of FRED series, via the FRED API real-time parameters.

ALFRED is the same API as FRED with a real-time window: realtime_start=1776-07-04 and realtime_end=9999-12-31 returns every
(value, realtime_start, realtime_end) combination, i.e. each revision of each observation. Needs a free FRED_API_KEY.
API limit 120 requests/minute (paced at ~100).

Series ids are listed from fred/releases and fred/release/series (1000 per page; each series once), then for each:
  series/vintagedates -> every date on which the series changed
  series/observations (all real-time periods) -> alfred/<id>.json = {"series_id", "vintage_dates", "rows": [[realtime_start, realtime_end, date, value]]}

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N series of the first release that has revisions (GDP release first)
  limit=None -> every series of every release, resumable (existing files are skipped)
"""

import json
import time
from pathlib import Path

from ofd import config, http

API = "https://api.stlouisfed.org/fred/"
HOW = (
    "Free key: sign in or create a free account at https://fredaccount.stlouisfed.org/apikeys , click Request API Key, "
    "and add FRED_API_KEY=<32-character key> to .env (the same key serves FRED and ALFRED)"
)
PAUSE = 0.6
ALL_TIME = {"realtime_start": "1776-07-04", "realtime_end": "9999-12-31"}


def call(key, path, **params):
    params.update({"api_key": key, "file_type": "json"})
    time.sleep(PAUSE)
    return http.get_json(API + path, params=params, timeout=180)


def release_ids(key):
    rels = call(key, "releases", limit=1000).get("releases", [])
    ids = [r["id"] for r in rels]
    # release 53 = Gross Domestic Product: heavily revised, so it makes the best sample
    return ([53] if 53 in ids else []) + [i for i in ids if i != 53]


def series_ids(key, limit=None):
    seen = set()
    for rid in release_ids(key):
        offset = 0
        while True:
            page = call(
                key, "release/series", release_id=rid, limit=1000, offset=offset, order_by="popularity", sort_order="desc", **ALL_TIME
            )
            rows = page.get("seriess", [])
            for s in rows:
                if s["id"] not in seen:
                    seen.add(s["id"])
                    yield s["id"]
                    if limit is not None and len(seen) >= limit:
                        return
            offset += len(rows)
            if not rows or offset >= int(page.get("count", 0)):
                break


def vintage_dates(key, sid):
    out, offset = [], 0
    while True:
        page = call(key, "series/vintagedates", series_id=sid, limit=10000, offset=offset, **ALL_TIME)
        rows = page.get("vintage_dates", [])
        out.extend(rows)
        offset += len(rows)
        if not rows or offset >= int(page.get("count", 0)):
            return out


def all_vintage_rows(key, sid):
    out, offset = [], 0
    while True:
        page = call(key, "series/observations", series_id=sid, limit=100000, offset=offset, **ALL_TIME)
        rows = page.get("observations", [])
        out.extend([o["realtime_start"], o["realtime_end"], o["date"], o["value"]] for o in rows)
        offset += len(rows)
        if not rows or offset >= int(page.get("count", 0)):
            return out


def fetch(out_dir, limit=None):
    key = config.require("FRED_API_KEY", HOW)
    out_dir = Path(out_dir)
    (out_dir / "alfred").mkdir(parents=True, exist_ok=True)
    files, n, rows_total = [], 0, 0
    for sid in series_ids(key, limit):
        dest = out_dir / "alfred" / (sid + ".json")
        if not dest.exists():
            rows = all_vintage_rows(key, sid)
            dest.write_text(json.dumps({"series_id": sid, "vintage_dates": vintage_dates(key, sid), "rows": rows}), encoding="utf-8")
            rows_total += len(rows)
        files.append(str(dest))
        n += 1
    return {"files": files[:30], "records": rows_total, "notes": "%d series, %d vintage rows" % (n, rows_total)}
