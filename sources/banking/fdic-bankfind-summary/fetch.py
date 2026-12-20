"""Fetch fdic-bankfind-summary: FDIC BankFind "Summary of Deposits-style" annual aggregates (/banks/summary).

One record per (year, state / region / national group): sums of ~hundreds of Call Report variables
(assets, deposits, loans by type, income lines, employees, charter-class counts, failures) for all
FDIC-insured institutions, 1934 onward. This is the data behind the FDIC's historical statistics and the
aggregate rows of the Quarterly Banking Profile history.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent rows
  limit=None -> all rows (about 8,100), paged 2,000 at a time, one JSONL file per page (resumable)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://api.fdic.gov/banks/summary"
PAGE = 2000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = {"sort_by": "YEAR", "sort_order": "DESC", "format": "json"}
    files, n, offset = [], 0, 0
    while True:
        size = PAGE if limit is None else min(PAGE, limit - n)
        dest = out_dir / ("summary-%06d.jsonl" % offset)
        if limit is None and dest.exists():
            rows = sum(1 for _ in open(dest, encoding="utf-8"))
            total = None
        else:
            d = http.get_json(URL, params=dict(base, limit=size, offset=offset))
            rows_list = [r["data"] for r in d.get("data", [])]
            total = d.get("meta", {}).get("total")
            dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows_list), encoding="utf-8")
            rows = len(rows_list)
        files.append(str(dest))
        n += rows
        offset += rows
        if rows == 0 or (limit is not None and n >= limit) or (total is not None and offset >= total) or rows < size:
            break
    return {"files": files, "records": n, "notes": "%d rows" % n}
