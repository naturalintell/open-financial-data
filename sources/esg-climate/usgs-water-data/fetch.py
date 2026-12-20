"""Fetch usgs-water-data: USGS Water Data OGC API (monitoring locations, time-series metadata, daily values, field measurements, code tables).

The modernised USGS Water Data API (https://api.waterdata.usgs.gov/ogcapi/v0/) replaces the legacy NWIS web services. Every
collection is paged with a server-side cursor: the `next` link in each GeoJSON page. Without a key the API allows
50 requests per hour per IP; with a free key (sent as the X-Api-Key header) 1,000 per hour. Set USGS_WATERDATA_API_KEY in .env
to use one (optional: the sample works without it). Pages are saved as JSON with geometry omitted.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N features of each collection in SAMPLE_COLLECTIONS (one request each)
  limit=None -> every collection in COLLECTIONS, following cursors until exhausted; the next-cursor URL is stored in
                <collection>/_state.json so an interrupted run resumes (HTTP 429 stops the run cleanly and reports it)
"""

import json
from pathlib import Path

from ofd import config, http

BASE = "https://api.waterdata.usgs.gov/ogcapi/v0/collections/%s/items"
CODE_TABLES = [
    "parameter-codes",
    "site-types",
    "statistic-codes",
    "states",
    "counties",
    "agency-codes",
    "medium-codes",
    "methods",
    "hydrologic-unit-codes",
]
COLLECTIONS = CODE_TABLES + [
    "monitoring-locations",
    "time-series-metadata",
    "field-measurements-metadata",
    "daily",
    "field-measurements",
    "peaks",
    "channel-measurements",
]
SAMPLE_COLLECTIONS = ["parameter-codes", "monitoring-locations", "time-series-metadata", "daily", "peaks"]
PAGE = 10000


def _headers():
    key = config.get("USGS_WATERDATA_API_KEY")
    return {"X-Api-Key": key} if key else None


def _page(url, params=None):
    return http.get_json(url, params=params, headers=_headers(), timeout=180)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    names = SAMPLE_COLLECTIONS if limit is not None else COLLECTIONS
    for name in names:
        cdir = out_dir / name
        cdir.mkdir(exist_ok=True)
        state = cdir / "_state.json"
        if limit is not None:
            data = _page(BASE % name, {"f": "json", "limit": limit, "skipGeometry": "true"})
            dest = cdir / (name + "_p00001.json")
            dest.write_text(json.dumps(data.get("features", []), ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            records += len(data.get("features", []))
            continue
        st = json.loads(state.read_text()) if state.exists() else {"n": 0, "next": None, "done": False}
        if st["done"]:
            continue
        try:
            while True:
                if st["next"]:
                    data = _page(st["next"])
                else:
                    data = _page(BASE % name, {"f": "json", "limit": PAGE, "skipGeometry": "true"})
                feats = data.get("features", [])
                if feats:
                    st["n"] += 1
                    dest = cdir / ("%s_p%05d.json" % (name, st["n"]))
                    dest.write_text(json.dumps(feats, ensure_ascii=False), encoding="utf-8")
                    files.append(str(dest))
                    records += len(feats)
                nxt = [l["href"] for l in data.get("links", []) if l.get("rel") == "next"]
                st["next"] = nxt[0] if nxt and feats else None
                if not st["next"]:
                    st["done"] = True
                state.write_text(json.dumps(st))
                if st["done"]:
                    break
        except http.FetchError as e:
            state.write_text(json.dumps(st))
            notes.append("%s stopped at page %d: %s" % (name, st["n"], str(e)[:80]))
            break
    return {"files": files[:20], "records": records, "notes": "; ".join(notes) or "collections: " + ", ".join(names)}
