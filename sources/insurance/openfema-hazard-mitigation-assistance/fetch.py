"""Fetch openfema-hazard-mitigation-assistance: OpenFEMA Hazard Mitigation Assistance subapplications, financial transactions and plans.

OpenFEMA keyless paged API: https://www.fema.gov/api/open/<version>/<Entity>?$top=N&$skip=K (max $top 10000).
Each page is written as a JSON-lines file so an interrupted run resumes by skipping pages that already exist.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N records of each entity (one request each)
  limit=None -> every record of every entity, paged by 10000, resumable
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.fema.gov/api/open/"
ENTITIES = [
    ("v2", "HmaSubapplications"),
    ("v1", "HmaSubapplicationsFinancialTransactions"),
    ("v1", "HmaSubapplicationsProjectSiteInventories"),
    ("v1", "HmaSubapplicationsByNfipCrsCommunities"),
    ("v3", "HazardMitigationGrantProgramDisasterSummaries"),
    ("v1", "HazardMitigationPlanStatuses"),
]  # (version, entity)
PAGE = 10000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for version, entity in ENTITIES:
        url = "%s%s/%s" % (API, version, entity)
        first = http.get_json(url, params={"$top": 1, "$inlinecount": "allpages"})
        total = first.get("metadata", {}).get("count") or 0
        want = total if limit is None else min(limit, total or limit)
        skip = 0
        while skip < want:
            n = min(PAGE, want - skip)
            dest = out_dir / ("%s_%07d.jsonl" % (entity, skip))
            if limit is not None or not dest.exists():
                page = http.get_json(url, params={"$top": n, "$skip": skip}, timeout=180)
                rows = page.get(entity) or []
                dest.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
                records += len(rows)
                if not rows:
                    break
            files.append(str(dest))
            skip += n
        notes.append("%s: %s total" % (entity, total))
    return {"files": files, "records": records, "notes": "; ".join(notes)}
