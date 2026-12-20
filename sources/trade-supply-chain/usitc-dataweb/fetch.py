"""Fetch usitc-dataweb: USITC DataWeb trade data through its authenticated v2 API (saved queries).

DataWeb serves Census import/export data enriched with tariff provision, duty, freight and special programme fields.
The API (https://www.usitc.gov/applications/dataweb/api/dataweb_query_api.html) needs a DataWeb account (Login.gov) and
a bearer token that is valid for six months:
  GET  https://datawebws.usitc.gov/dataweb/api/v2/savedQuery/getAllSavedQueries   -> {"list": [query objects]}
  POST https://datawebws.usitc.gov/dataweb/api/v2/report2/runReport  (body = a saved query object) -> {"dto": {"tables": [...]}}

The human builds the queries once in the DataWeb UI (Trade -> New Request -> Save a Copy); this fetcher then runs every
saved query and stores the raw JSON result (all tables, all measures) per query.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N saved queries
  limit=None -> every saved query, resumable (existing result files skipped)

NOTE: written from the official API guide; it could not be run without a token.
"""

import json
import re
from pathlib import Path

from ofd import config, http

BASE = "https://datawebws.usitc.gov/dataweb"
HELP = "DataWeb token: sign in at https://dataweb.usitc.gov/sign-in, open the API tab, Generate Token; add USITC_DATAWEB_TOKEN=... to .env"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    token = config.require("USITC_DATAWEB_TOKEN", HELP)
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json; charset=utf-8"}
    queries = http.get_json(BASE + "/api/v2/savedQuery/getAllSavedQueries", headers=headers).get("list", [])
    files, records = [], 0
    for q in queries[:limit] if limit is not None else queries:
        name = re.sub(r"[^A-Za-z0-9_.-]+", "_", q.get("savedQueryName") or "query")[:80]
        dest = out_dir / (name + ".json")
        if dest.exists():
            files.append(str(dest))
            continue
        resp = http.get(BASE + "/api/v2/report2/runReport", method="POST", headers=headers, json_body=q, timeout=300)
        body = resp.json()
        dest.write_text(json.dumps({"query": q, "result": body}, ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
        for table in (body.get("dto") or {}).get("tables", []):
            for group in table.get("row_groups", []):
                records += len(group.get("rowsNew", []))
    return {"files": files, "records": records, "notes": "%d saved queries available" % len(queries)}
