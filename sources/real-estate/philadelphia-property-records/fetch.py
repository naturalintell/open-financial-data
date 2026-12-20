"""Fetch philadelphia-property-records: City of Philadelphia property data served from the OpenDataPhilly CARTO SQL API.

Tables (https://phl.carto.com/api/v2/sql): rtt_summary (recorded deeds, mortgages and other documents with grantors, grantees,
consideration and transfer tax), opa_properties_public (current property characteristics, sale price and date, market value),
assessments (annual assessed values per parcel), li_violations (Licenses and Inspections code violations).
Pages by keyset (cartodb_id > last id, 50,000 rows each), one JSONL file per page, resumable. Geometry columns are dropped.
  limit=N    -> sample mode: first N rows of every table
  limit=None -> every row of every table
"""

import json
from pathlib import Path

from ofd import http

SQL = "https://phl.carto.com/api/v2/sql"
TABLES = ["opa_properties_public", "rtt_summary", "assessments", "li_violations"]
PAGE = 50000


def columns(table):
    r = http.get_json(SQL, params={"q": "select * from %s limit 0" % table}, timeout=120, retries=3)
    return [c for c in r["fields"] if not c.startswith("the_geom")]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for table in TABLES:
        cols = ", ".join(columns(table))
        last, got, page = 0, 0, 0
        while True:
            size = PAGE if limit is None else min(PAGE, limit - got)
            if size <= 0:
                break
            dest = out_dir / ("%s__%05d.jsonl" % (table, page))
            if dest.exists():
                rows = [json.loads(x) for x in open(dest, encoding="utf-8")]
            else:
                q = "select %s from %s where cartodb_id > %d order by cartodb_id limit %d" % (cols, table, last, size)
                rows = http.get_json(SQL, params={"q": q}, timeout=300, retries=4)["rows"]
                if rows:
                    tmp = dest.with_suffix(".part")
                    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
                    tmp.rename(dest)
            if not rows:
                break
            files.append(str(dest))
            total += len(rows)
            got += len(rows)
            last = rows[-1]["cartodb_id"]
            page += 1
            if len(rows) < size:
                break
    return {"files": files, "records": total, "notes": "%d tables" % len(TABLES)}
