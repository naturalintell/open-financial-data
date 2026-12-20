"""Fetch fdic-bankfind-institutions: every FDIC-insured institution, active and inactive.

fetch(out_dir, limit=None) downloads the dataset into out_dir.
  limit=N    -> sample mode: stop after N institutions (used by `./ofd test`)
  limit=None -> all ~28k institutions (3 requests)
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.fdic.gov/banks/institutions"
PAGE = 10000  # API maximum


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "institutions.jsonl"
    offset = 0
    n = 0
    total = None
    with open(out, "w", encoding="utf-8") as fh:
        while True:
            size = PAGE if limit is None else min(PAGE, limit - n)
            page = http.get_json(API, params={"limit": size, "offset": offset, "sort_by": "CERT", "sort_order": "ASC", "format": "json"})
            rows = page.get("data") or []
            total = (page.get("meta") or {}).get("total", total)
            for row in rows:
                fh.write(json.dumps(row.get("data", row), ensure_ascii=False) + "\n")
                n += 1
            offset += len(rows)
            if not rows or (total is not None and offset >= total) or (limit is not None and n >= limit):
                break
    return {"files": [str(out)], "records": n, "notes": "API reports %s institutions in total" % total}
