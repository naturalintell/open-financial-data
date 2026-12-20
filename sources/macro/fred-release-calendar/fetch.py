"""Fetch fred-release-calendar: every FRED/ALFRED data release and every date on which each release was published.

FRED API (free key, see manual_setup):
  GET /fred/releases                    release id, name, press-release flag, link (about 300 releases: Employment Situation,
                                        CPI, GDP, H.15, FOMC, Industrial Production, ...)
  GET /fred/releases/dates              (release_id, date) for every release date; realtime_start/end widen the window to the
                                        whole history, include_release_dates_with_no_data=true also returns future/scheduled
                                        dates; paged 1000 at a time with offset
  GET /fred/release/dates?release_id=N  per release (alternative route)
  GET /fred/release/sources, /fred/release/tables   publishing agency and the table layout of each release

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the release list plus the N most recent pages (1000 rows) of release dates
  limit=None -> the release list, sources per release, and every release date back to 1776 (resumable by offset)
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://api.stlouisfed.org/fred/"


def fetch(out_dir, limit=None):
    key = config.require("FRED_API_KEY", "Free key: https://fred.stlouisfed.org/docs/api/api_key.html")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = {"api_key": key, "file_type": "json"}
    rel = http.get_json(API + "releases", params=dict(base, limit=1000))
    releases = rel.get("releases") or []
    (out / "releases.json").write_text(json.dumps(releases), encoding="utf-8")
    files, rows, offset, page = [str(out / "releases.json")], 0, 0, 0
    while limit is None or page < limit:
        dest = out / ("release-dates-%06d.json" % offset)
        if not dest.exists() or limit is not None:
            d = http.get_json(
                API + "releases/dates",
                params=dict(
                    base,
                    realtime_start="1776-07-04",
                    realtime_end="9999-12-31",
                    include_release_dates_with_no_data="true",
                    order_by="release_date",
                    sort_order="desc",
                    limit=1000,
                    offset=offset,
                ),
            )
            dest.write_text(json.dumps(d), encoding="utf-8")
        else:
            d = json.loads(dest.read_text(encoding="utf-8"))
        n = len(d.get("release_dates") or [])
        rows += n
        files.append(str(dest))
        offset += 1000
        page += 1
        if n < 1000 or offset >= int(d.get("count") or 0):
            break
    if limit is None:
        srcs = {}
        for r in releases:
            srcs[r["id"]] = http.get_json(API + "release/sources", params=dict(base, release_id=r["id"])).get("sources")
        (out / "release-sources.json").write_text(json.dumps(srcs), encoding="utf-8")
        files.append(str(out / "release-sources.json"))
    return {"files": files[:20], "records": rows + len(releases), "notes": "%d releases, %d release dates" % (len(releases), rows)}
