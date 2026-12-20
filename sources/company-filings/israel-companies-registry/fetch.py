"""Fetch israel-companies-registry: Israel Corporations Authority register of companies (data.gov.il, CKAN datastore).

Resource f004176c-b85f-4542-8901-7b3176f9a054 (package ica_companies): company number, Hebrew/English name,
type, status, purpose, incorporation date, address, violating-company flag.

The static CSV download (e.data.gov.il/.../download/*.csv) answers HTTP 403 to non-browser clients (CDN rule), and we
do not spoof a browser, so the keyless route is the CKAN datastore API, paged 32,000 records per request.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N records (same paging code, fewer pages)
  limit=None -> every record (~735k, ~23 requests), one JSON-lines chunk per page, resumable
"""

import json
from pathlib import Path

from ofd import http

RID = "f004176c-b85f-4542-8901-7b3176f9a054"
SEARCH = "https://data.gov.il/api/3/action/datastore_search"
PAGE = 32000  # CKAN datastore maximum per request


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, offset, total = [], 0, 0, None
    while limit is None or offset < limit:
        n = PAGE if limit is None else min(PAGE, limit - offset)
        # sample chunks are partial: keep them out of the full run's chunk names
        dest = out_dir / ("companies_%08d%s.jsonl" % (offset, "" if limit is None else ".sample"))
        if dest.exists() and limit is None:
            rows = sum(1 for _ in open(dest, encoding="utf-8"))
        else:
            d = http.get_json(SEARCH, params={"resource_id": RID, "limit": n, "offset": offset, "sort": "_id asc"}, timeout=180)["result"]
            total = d.get("total")
            recs = d["records"]
            rows = len(recs)
            tmp = dest.with_name(dest.name + ".part")
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
            tmp.replace(dest)
        files.append(str(dest))
        records += rows
        if rows < n:
            break
        offset += rows
    return {"files": files[:30], "records": records, "notes": "datastore total=%s" % total}
