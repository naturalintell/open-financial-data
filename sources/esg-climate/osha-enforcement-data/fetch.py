"""Fetch osha-enforcement-data: OSHA inspections, violations/penalties, accidents, injuries and accident narratives
from the US Department of Labor Open Data Portal API (v4).

Needs a free API key (DOL_API_KEY). The old keyless bulk files (enfxfr.dol.gov/data_catalog/OSHA/*.csv.zip) now
redirect to the portal, and osha.gov itself rejects non-browser clients (HTTP 403), so the keyed API is the route.

  GET https://apiprod.dol.gov/v4/get/OSHA/{table}/json?limit=10000&offset=N&X-API-KEY=<key>
  (the DOL API user guide documents the key as the X-API-KEY query parameter; it is also sent as a header.
  A request returns at most 10,000 records or 5 MB, whichever comes first, so paging advances by rows returned.)

Tables: inspection, violation, violation_event, violation_gen_duty_std, accident, accident_injury,
accident_abstract, optional_info, related_activity, strategic_codes.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of every table
  limit=None -> every row of every table, 10,000-row JSON-lines blocks (resumable: finished blocks are skipped)
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://apiprod.dol.gov/v4/get/OSHA/%s/json"
PAGE = 10000
TABLES = [
    "inspection",
    "violation",
    "violation_event",
    "violation_gen_duty_std",
    "accident",
    "accident_injury",
    "accident_abstract",
    "optional_info",
    "related_activity",
    "strategic_codes",
]


def _rows(payload):
    if isinstance(payload, list):
        return payload
    for key in ("data", "results", "rows"):
        if isinstance(payload.get(key), list):
            return payload[key]
    return []


def fetch(out_dir, limit=None):
    key = config.require("DOL_API_KEY", "Free key: register at https://dataportal.dol.gov/registration , then add DOL_API_KEY=... to .env")
    out_dir = Path(out_dir)
    files, total = [], 0
    for table in TABLES:
        offset = 0
        while limit is None or offset < limit:
            size = PAGE if limit is None else min(PAGE, limit - offset)
            dest = out_dir / table / ("%s_%09d.jsonl" % (table, offset))
            if dest.exists():
                n = sum(1 for _ in open(dest, encoding="utf-8"))
            else:
                payload = http.get_json(
                    API % table, params={"limit": size, "offset": offset, "X-API-KEY": key}, headers={"X-API-KEY": key}, timeout=180
                )
                rows = _rows(payload)
                n = len(rows)
                if n:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            if not n:
                break
            files.append(str(dest))
            total += n
            offset += n
            # a short page is NOT the end: the API caps a response at 5 MB; stop only on an empty page
            if limit is not None and offset >= limit:
                break
    return {"files": files[:30], "records": total, "notes": "%d rows over %d tables" % (total, len(TABLES))}
