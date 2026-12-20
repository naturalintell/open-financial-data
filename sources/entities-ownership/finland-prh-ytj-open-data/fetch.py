"""Fetch finland-prh-ytj-open-data: Finnish Business Information System (YTJ) open API v3 run by
PRH (Finnish Patent and Registration Office) - every Finnish company with names, addresses, legal
form, industry (TOL), auxiliary names, registered entries and status history.

API: https://avoindata.prh.fi/opendata-ytj-api/v3/companies  (keyless, JSON, 100 per page, `page`
parameter). Without filters the API pages the whole register (about 832,000 companies = 8,319
pages) in a stable business-ID order, with no depth limit, so the full run simply walks the pages.
Date-window filters are NOT used because roughly 27,000 companies have no registration date and
would be skipped by them.

fetch(out_dir, limit=None)
  limit=N    -> the first pages of the same listing until N companies are written
  limit=None -> every page, 50 pages (5,000 companies) per JSONL chunk; existing chunks are skipped
"""

import json
from pathlib import Path

from ofd import http

API = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"
PAGES_PER_CHUNK = 50


def _pages(first, last, out, limit=None):
    """Write companies of pages first..last (inclusive) to `out`; returns (count, totalResults)."""
    n, total = 0, None
    with open(out, "w", encoding="utf-8") as fh:
        for page in range(first, last + 1):
            d = http.get_json(API, params={"page": page})
            total = d.get("totalResults", 0)
            rows = d.get("companies", [])
            for c in rows:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
                n += 1
                if limit and n >= limit:
                    return n, total
            if len(rows) < 100:
                break
    return n, total


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        out = out_dir / "companies_first_pages.jsonl"
        n, total = _pages(1, max(1, -(-limit // 100)), out, limit)
        return {"files": [str(out)], "records": n, "notes": "register total %s" % total}
    first = http.get_json(API, params={"page": 1}).get("totalResults", 0)
    npages = -(-first // 100)
    files, count = [], 0
    for start in range(1, npages + 1, PAGES_PER_CHUNK):
        out = out_dir / ("companies_p%05d.jsonl" % start)
        if not out.exists():
            tmp = out.with_suffix(".part")
            n, _ = _pages(start, min(start + PAGES_PER_CHUNK - 1, npages), tmp)
            tmp.rename(out)
            count += n
        files.append(str(out))
    return {"files": files, "records": count, "notes": "register total %d in %d pages" % (first, npages)}
