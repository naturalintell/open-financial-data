"""Fetch uk-ons: the UK Office for National Statistics "Customise my data" dataset API (api.beta.ons.gov.uk/v1), keyless.

~340 multidimensional datasets: CPIH/CPI, retail sales, labour market, regional GDP, house prices by local authority, trade by
country and service, population estimates, business counts, ... Each dataset has editions and numbered versions; every version
has a CSV download on download.ons.gov.uk. This fetcher takes the latest version of each dataset's latest edition.

Saved files:
  catalogue.json                 dataset list as served (descriptions, contacts, methodology links, taxonomy)
  {dataset_id}__v{n}.csv         the CSV of the latest version
  {dataset_id}__v{n}.meta.json   version metadata (dimensions, release date, usage notes)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N datasets (economic ones first) whose CSV is under 5 MB
  limit=None -> all datasets, resumable (existing files skipped)
The older time-series website API (www.ons.gov.uk/.../timeseries/{CDID}/{dataset}/data, ~50,000 CDID series) is not covered here; see leads.
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.beta.ons.gov.uk/v1"
SAMPLE_MAX = 5_000_000
PRIORITY = [
    "cpih01",
    "gdp-to-four-decimal-places",
    "retail-sales-index",
    "trade",
    "regional-gdp-by-quarter",
    "house-prices-local-authority",
    "labour-market",
]


def _catalogue():
    items, offset = [], 0
    while True:
        page = http.get_json(API + "/datasets", params={"limit": 100, "offset": offset})
        items += page["items"]
        offset += page["count"]
        if not page["count"] or offset >= page["total_count"]:
            return items


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _catalogue()
    (out_dir / "catalogue.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    items.sort(key=lambda it: PRIORITY.index(it["id"]) if it["id"] in PRIORITY else len(PRIORITY))  # economics first
    files, nbytes, done, skipped = [str(out_dir / "catalogue.json")], 0, 0, 0
    for it in items:
        if limit is not None and done >= limit:
            break
        ref = (it.get("links") or {}).get("latest_version")
        if not ref:
            skipped += 1
            continue
        ver = http.get_json(ref["href"])
        csv = (ver.get("downloads") or {}).get("csv")
        if not csv:
            skipped += 1
            continue
        if limit is not None and int(csv.get("size") or 0) > SAMPLE_MAX:
            continue
        stem = "%s__v%s" % (it["id"], ver.get("version", ref.get("id")))
        dest, meta = out_dir / (stem + ".csv"), out_dir / (stem + ".meta.json")
        if not dest.exists():
            http.download(csv["href"], dest, timeout=600)
        meta.write_text(json.dumps(ver, ensure_ascii=False), encoding="utf-8")
        files += [str(dest), str(meta)]
        nbytes += dest.stat().st_size
        done += 1
    return {
        "files": files,
        "records": done,
        "notes": "%d of %d datasets, %d CSV bytes (%d without a CSV)" % (done, len(items), nbytes, skipped),
    }
