"""Fetch allegheny-county-property-assessments-sales: Allegheny County (Pittsburgh, PA) assessments and sales via the WPRDC CKAN datastore.

Resources: property assessments (65855e14-549e-4992-b5be-d629afc676fa, one row per parcel with owner, use, year built,
land and building assessed values, last sale) and property sales (5bbe6c55-bce6-4edb-9d04-68edeb6bf7b1, every recorded
deed transfer with price, date, grantor and grantee).
CKAN datastore_search pages by offset (32,000 rows); one JSONL file per page, resumable.
  limit=N    -> sample mode: first N rows of each resource
  limit=None -> every row of both resources
"""

import json
from pathlib import Path

from ofd import http

API = "https://data.wprdc.org/api/3/action/datastore_search"
RESOURCES = {
    "assessments": "65855e14-549e-4992-b5be-d629afc676fa",
    "sales": "5bbe6c55-bce6-4edb-9d04-68edeb6bf7b1",
}
PAGE = 32000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name, rid in RESOURCES.items():
        offset = 0
        while True:
            size = PAGE if limit is None else min(PAGE, limit - offset)
            if size <= 0:
                break
            dest = out_dir / ("%s__%09d.jsonl" % (name, offset))
            if dest.exists():
                n = sum(1 for _ in open(dest, "rb"))
            else:
                r = http.get_json(API, params={"resource_id": rid, "limit": size, "offset": offset, "sort": "_id"}, timeout=300, retries=4)
                rows = r["result"]["records"]
                n = len(rows)
                if n:
                    tmp = dest.with_suffix(".part")
                    tmp.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
                    tmp.rename(dest)
            if n:
                files.append(str(dest))
                total += n
            offset += n
            if n < size:
                break
    return {"files": files, "records": total, "notes": "%d resources" % len(RESOURCES)}
