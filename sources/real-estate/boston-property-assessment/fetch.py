"""Fetch boston-property-assessment: City of Boston annual property assessment roll, one table per fiscal year.

The CKAN package "property-assessment" on data.boston.gov lists one CSV resource per fiscal year (FY2009 onward) plus PDF
data keys. Direct CSV downloads redirect to pre-signed S3 URLs that the standard-library client cannot replay (signature
mismatch), so the fetcher reads the same data through the CKAN datastore API (datastore_search, 32,000 rows per page).
Years without an active datastore table are reported in the notes and skipped. New fiscal years are picked up from the
package metadata.
  limit=N    -> sample mode: first N rows of the newest fiscal year
  limit=None -> every fiscal year with a datastore table, one JSONL file per page, resumable
"""

import json
import re
from pathlib import Path

from ofd import http

PKG = "https://data.boston.gov/api/3/action/package_show"
API = "https://data.boston.gov/api/3/action/datastore_search"
PAGE = 32000


def resources():
    res = http.get_json(PKG, params={"id": "property-assessment"}, timeout=60)["result"]["resources"]
    out = []
    for r in res:
        url = (r.get("url") or "").lower()
        if url.endswith(".csv") and r.get("datastore_active"):
            m = re.search(r"(fy\d{4}|data\d{4}|ast\d{4}|fy\d\d|20\d\d)", url)
            out.append((r["id"], m.group(1) if m else r["id"][:8]))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = resources()
    if not res:
        raise http.FetchError("no datastore-backed CSV resources in package property-assessment", None, PKG)
    files, total = [], 0
    for rid, tag in res[:1] if limit is not None else res:
        offset = 0
        while True:
            size = PAGE if limit is None else min(PAGE, limit - offset)
            if size <= 0:
                break
            dest = out_dir / ("assessment_%s__%09d.jsonl" % (tag, offset))
            if dest.exists():
                n = sum(1 for _ in open(dest, "rb"))
            else:
                r = http.get_json(API, params={"resource_id": rid, "limit": size, "offset": offset}, timeout=300, retries=4)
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
    return {"files": files, "records": total, "notes": "%d datastore-backed fiscal years" % len(res)}
