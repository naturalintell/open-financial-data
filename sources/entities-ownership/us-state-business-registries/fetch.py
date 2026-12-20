"""Fetch us-state-business-registries: state business-entity registers published on Socrata open-data portals.

Secretary-of-State style registers are the US counterpart of Companies House, but only a few states open them
in bulk. This source pulls the large Socrata datasets (SODA API, no key needed at this volume):
  NY  Active Corporations (n9v6-gdp6), corporation name history (ekwr-p59j), entity status history (3gg2-jgnp)
  CO  Business Entities in Colorado (4ykn-tg5h)
  CT  Business Registry: business master (n7gp-d28j), principals (ka36-64k6), filing history (ah3s-bes7)
  OR  Active Businesses - ALL (tckn-sxa6)
  TX  Active Franchise Tax Permit Holders (9cir-efmm)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows (ordered by :id) of every dataset
  limit=None -> every row of every dataset, paged 50,000 at a time into page files, resumable per page
"""

from pathlib import Path

from ofd import http

DATASETS = [
    ("ny-active-corporations", "data.ny.gov", "n9v6-gdp6"),
    ("ny-corporation-name-history", "data.ny.gov", "ekwr-p59j"),
    ("ny-entity-status-history", "data.ny.gov", "3gg2-jgnp"),
    ("co-business-entities", "data.colorado.gov", "4ykn-tg5h"),
    ("ct-business-registry", "data.ct.gov", "n7gp-d28j"),
    ("ct-business-principals", "data.ct.gov", "ka36-64k6"),
    ("ct-business-filing-history", "data.ct.gov", "ah3s-bes7"),
    ("or-active-businesses", "data.oregon.gov", "tckn-sxa6"),
    ("tx-active-franchise-taxpayers", "data.texas.gov", "9cir-efmm"),
]
PAGE = 50000


def _count(host, rid):
    return int(http.get_json("https://%s/resource/%s.json" % (host, rid), params={"$select": "count(*)"})[0]["count"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, notes = [], 0, []
    for name, host, rid in DATASETS:
        url = "https://%s/resource/%s.csv" % (host, rid)
        total = _count(host, rid)
        notes.append("%s=%d" % (name, total))
        ddir = out_dir / name
        ddir.mkdir(exist_ok=True)
        if limit is not None:
            dest = ddir / "sample.csv"
            dest.write_bytes(http.get(url, params={"$limit": limit, "$order": ":id"}).content)
            files.append(str(dest))
            rows += limit
            continue
        for off in range(0, total, PAGE):
            dest = ddir / ("page-%08d.csv" % off)
            if not dest.exists():
                data = http.get(url, params={"$limit": PAGE, "$offset": off, "$order": ":id"}, timeout=180).content
                dest.with_suffix(".part").write_bytes(data)
                dest.with_suffix(".part").replace(dest)
            files.append(str(dest))
        rows += total
    return {"files": files[:30], "records": rows, "notes": "dataset row counts: " + ", ".join(notes)}
