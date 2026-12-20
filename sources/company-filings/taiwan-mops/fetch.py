"""Fetch taiwan-mops: Taiwan listed-company disclosure data (MOPS content) via the exchanges' open-data APIs.

The MOPS site (mops.twse.com.tw) is a JavaScript/session-based portal. Its content is republished as
keyless JSON by the TWSE OpenAPI (listed companies) and the TPEx OpenAPI (OTC/emerging companies):
  https://openapi.twse.com.tw/v1/swagger.json   (143 endpoints: t187ap* = MOPS data sets)
  https://www.tpex.org.tw/openapi/swagger.json  (225 endpoints)
Each endpoint returns the latest snapshot of one dataset: daily material information (full Chinese text),
monthly revenue, income statements and balance sheets by industry, dividends, director pay, insider holdings,
ESG disclosures, governance, penalties, shareholder meetings, etc.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N endpoints (MOPS-style opendata/ paths first)
  limit=None -> every GET endpoint of both APIs, one JSON file each (resumable)
Snapshots are overwritten by the publisher daily; the scraping run should be repeated on a schedule to build history.
"""

import json
from pathlib import Path

from ofd import http

APIS = [
    ("twse", "https://openapi.twse.com.tw/v1", "https://openapi.twse.com.tw/v1/swagger.json"),
    ("tpex", "https://www.tpex.org.tw/openapi/v1", "https://www.tpex.org.tw/openapi/swagger.json"),
]


def _paths(swagger):
    paths = [p for p, v in swagger.get("paths", {}).items() if "get" in v]
    # company-disclosure datasets first
    return sorted(paths, key=lambda p: (0 if ("opendata/" in p or p.startswith("/mopsfin") or "t187" in p) else 1, p))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, done = [], 0, 0
    for name, base, spec in APIS:
        for p in _paths(http.get_json(spec)):
            if limit is not None and done >= limit:
                break
            dest = out_dir / name / (p.strip("/").replace("/", "__") + ".json")
            if not dest.exists():
                try:
                    r = http.get(base + p)
                except http.FetchError:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.content)
            try:
                data = json.loads(dest.read_text(encoding="utf-8-sig"))
                records += len(data) if isinstance(data, list) else 1
            except ValueError:
                pass
            files.append(str(dest))
            done += 1
    return {"files": files[:30], "records": records, "notes": "%d endpoints saved" % done}
