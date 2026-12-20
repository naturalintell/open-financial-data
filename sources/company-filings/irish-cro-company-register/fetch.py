"""Fetch irish-cro-company-register: Irish Companies Registration Office open data.

Two CKAN datastore tables on opendata.cro.ie (keyless):
  companies            every company ever registered (status, type, address, NACE code, last accounts date)
  financial-statements one row per filed set of accounts (company number, accounts-to-date, PDF file name),
                       one resource per filing year (2022 onward)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of each table
  limit=None -> every row (paged 32,000 at a time, resumable: finished tables are skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://opendata.cro.ie/api/3/action/"
PAGE = 32000


def _tables():
    out = []
    for pkg in ("companies", "financial-statements"):
        info = http.get_json(API + "package_show", params={"id": pkg})["result"]
        for r in info["resources"]:
            if r.get("datastore_active"):
                out.append((pkg, r["id"], (r.get("name") or r["id"]).replace(" ", "_")))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for pkg, rid, name in _tables():
        dest = out_dir / ("%s__%s.jsonl" % (pkg, name))
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        want = limit if limit is not None else None
        offset, rows = 0, 0
        tmp = dest.with_name(dest.name + ".part")
        with open(tmp, "w", encoding="utf-8") as fh:
            while want is None or rows < want:
                size = PAGE if want is None else min(PAGE, want - rows)
                res = http.get_json(API + "datastore_search", params={"resource_id": rid, "limit": size, "offset": offset})["result"]
                recs = res.get("records") or []
                if not recs:
                    break
                for rec in recs:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                rows += len(recs)
                offset += len(recs)
                if len(recs) < size:
                    break
        tmp.replace(dest)
        files.append(str(dest))
        total += rows
    return {"files": files, "records": total, "notes": "%d tables" % len(files)}
