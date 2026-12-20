"""Fetch ca-sco-pension-liabilities: California State Controller By The Numbers, pension and OPEB liability datasets.

Socrata open-data portal bythenumbers.sco.ca.gov. Datasets are discovered through the keyless catalog API
  https://api.us.socrata.com/api/catalog/v1?domains=bythenumbers.sco.ca.gov&q=pension     (and q=postemployment)
and each is paged with $limit/$offset from /resource/<id>.json: net pension asset/liability and net OPEB asset/liability of
counties, cities, special districts, transit operators, transportation planning agencies and retirement systems.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows of each dataset
  limit=None -> every row of every dataset (resumable: finished datasets skipped)
"""

import json
from pathlib import Path

from ofd import http

DOMAIN = "bythenumbers.sco.ca.gov"
CATALOG = "https://api.us.socrata.com/api/catalog/v1"
PAGE = 50000
KEYWORDS = ("pension", "postemployment", "retirement", "funding position", "rate of return")


def _datasets():
    seen = {}
    for q in ("pension", "postemployment", "retirement", "funding position", "rate of return"):
        res = http.get_json(CATALOG, params={"domains": DOMAIN, "q": q, "only": "datasets", "limit": 100})
        for r in res.get("results", []):
            x = r["resource"]
            nm = x["name"].lower()
            if x["type"] == "dataset" and any(w in nm for w in KEYWORDS):
                seen[x["id"]] = x["name"]
    return sorted(seen.items())


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for ds, name in _datasets():
        dest = out_dir / ("%s.jsonl" % ds)
        if dest.exists() and limit is None:
            files.append(str(dest))
            rows += sum(1 for _ in dest.open())
            continue
        n, offset = 0, 0
        part = dest.with_suffix(
            ".jsonl.part"
        )  # finished datasets are renamed, so an interrupted run never leaves a partial file that looks complete
        with part.open("w", encoding="utf-8") as fh:
            while True:
                size = PAGE if limit is None else min(PAGE, limit - n)
                if size <= 0:
                    break
                batch = http.get_json(
                    "https://%s/resource/%s.json" % (DOMAIN, ds), params={"$limit": size, "$offset": offset, "$order": ":id"}
                )
                for rec in batch:
                    rec["_dataset"] = name
                    fh.write(json.dumps(rec) + "\n")
                n += len(batch)
                offset += len(batch)
                if len(batch) < size:
                    break
        part.replace(dest)
        rows += n
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d datasets" % len(files)}
