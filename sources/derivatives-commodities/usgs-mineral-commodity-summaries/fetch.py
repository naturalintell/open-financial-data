"""Fetch usgs-mineral-commodity-summaries: USGS Mineral Commodity Summaries data releases (ScienceBase).

Each year USGS publishes the Mineral Commodity Summaries (MCS) as ScienceBase data releases: one all-commodity
item ("Mineral Commodity Summaries 2026 Data Release", with MCS2026_Commodities_Data.csv: production, imports,
exports, consumption, stocks, price and import reliance for about 90 minerals and materials) plus one item per
commodity per year (350 items, MCS 2022 to 2026 data releases). ScienceBase has a keyless JSON catalogue API:
  https://www.sciencebase.gov/catalog/items?q=...&format=json&max=100&offset=N&fields=title,files
The fetcher pages the search, then downloads every file (csv, xml metadata skipped) of each matched item.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest matching items
  limit=None -> every matching item, all files (resumable by file; about 7 MB of csv in 635 files)
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.sciencebase.gov/catalog/items"
QUERY = '"Mineral Commodity Summaries" "Data Release"'
KEEP = (".csv", ".zip", ".txt", ".xlsx")


def _items(limit):
    out, offset = [], 0
    while True:
        d = http.get_json(
            API,
            params={
                "q": QUERY,
                "format": "json",
                "max": 100,
                "offset": offset,
                "fields": "title,files,id,dates",
                "sort": "lastUpdated",
                "order": "desc",
            },
            retries=3,
        )
        batch = d.get("items", [])
        out.extend(b for b in batch if b.get("title", "").startswith("Mineral Commodity Summaries"))
        if limit and len(out) >= limit:
            return out[:limit]
        if not d.get("nextlink") or not batch:
            return out
        offset += 100


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _items(limit)
    files, nbytes, seen, dupes = [], 0, set(), 0
    for it in items:
        folder = out_dir / it["id"]
        (folder).mkdir(parents=True, exist_ok=True)
        (folder / "item.json").write_text(
            json.dumps({"id": it["id"], "title": it["title"], "files": [f["name"] for f in it.get("files", [])]}), encoding="utf-8"
        )
        for f in it.get("files", []):
            if not f["name"].lower().endswith(KEEP):
                continue
            key = (f["name"], f.get("size"))
            if key in seen:  # the 2026 releases repeat the same csv files in two items; fetch each once
                dupes += 1
                continue
            seen.add(key)
            dest = folder / f["name"]
            if not (dest.exists() and dest.stat().st_size > 0):
                http.download(f["downloadUri"] if "downloadUri" in f else f["url"], dest, retries=3)
            files.append(str(dest))
            nbytes += dest.stat().st_size
    return {
        "files": files[:40],
        "records": len(items),
        "notes": "%d items, %d files, %d bytes, %d repeated files skipped" % (len(items), len(files), nbytes, dupes),
    }
