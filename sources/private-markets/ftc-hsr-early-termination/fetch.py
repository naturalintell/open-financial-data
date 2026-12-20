"""Fetch ftc-hsr-early-termination: FTC Hart-Scott-Rodino early termination notices (api.ftc.gov).

JSON:API endpoint https://api.ftc.gov/v0/hsr-early-termination-notices, paged with page[limit] (max 50)
and page[offset]. One record = one deal granted early termination: transaction number, acquiring and
acquired party, acquired entities, date, title.

The sample works with data.gov's public DEMO_KEY (very low rate limit: 10 requests/hour per IP). A full run
(about 570 requests) needs a free personal key in FTC_API_KEY; without one the full run raises NeedsSetup.

fetch(out_dir, limit=None)
  limit=N    -> first N notices (one page of up to 50 per request)
  limit=None -> all pages, resumable (pages already on disk are skipped)
"""

import json
from pathlib import Path

from ofd import config, http

URL = "https://api.ftc.gov/v0/hsr-early-termination-notices"
PAGE = 50


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    pages = out_dir / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    key = config.get("FTC_API_KEY")
    if not key:
        if limit is None:
            config.require("FTC_API_KEY", "Free key: https://api.data.gov/signup/ (full run needs it; the sample uses DEMO_KEY)")
        key = "DEMO_KEY"
    n, offset, total, files = 0, 0, None, []
    while True:
        dest = pages / ("offset%06d.json" % offset)
        size = PAGE if not limit else min(PAGE, limit - n)
        cached = None
        if dest.exists() and limit is None:
            cached = json.loads(dest.read_text(encoding="utf-8"))
            if len(cached.get("data", [])) < PAGE:  # partial last page: new notices may have been added
                cached = None
        if cached is not None:
            data = cached
        else:
            data = http.get_json(
                URL,
                params={
                    "api_key": key,
                    "page[limit]": size,
                    "page[offset]": offset,
                    "sort[s][path]": "created",
                    "sort[s][direction]": "DESC",
                },
            )
            dest.write_text(json.dumps(data), encoding="utf-8")
        rows = data.get("data", [])
        total = (data.get("meta") or {}).get("count", total)
        files.append(str(dest))
        n += len(rows)
        offset += len(rows)
        if not rows or len(rows) < size or (limit and n >= limit):
            break
    return {"files": files, "records": n, "notes": "records_total reported by API: %s" % total}
