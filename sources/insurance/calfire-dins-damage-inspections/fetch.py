"""Fetch calfire-dins-damage-inspections: CAL FIRE post-fire structure damage inspections (DINS), all incidents merged.

Public ArcGIS FeatureServer behind the data.ca.gov package "cal-fire-damage-inspection-dins-data":
https://services1.arcgis.com/jUJYIo9tSA7EHvfZ/arcgis/rest/services/POSTFIRE_MASTER_DATA_SHARE/FeatureServer/0
~132k inspected structures (damage class, construction features, address, APN, assessed improved value, lat/lon).
Queries are paged by objectid with resultOffset; maxRecordCount is 2000.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N records (one request)
  limit=None -> every record, one JSON-lines file per 2000-record page, resumable
"""

import json
from pathlib import Path

from ofd import http

LAYER = "https://services1.arcgis.com/jUJYIo9tSA7EHvfZ/arcgis/rest/services/POSTFIRE_MASTER_DATA_SHARE/FeatureServer/0/query"
PAGE = 2000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    total = http.get_json(LAYER, params={"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    want = total if limit is None else min(limit, total)
    files, records, offset = [], 0, 0
    while offset < want:
        n = min(PAGE, want - offset)
        dest = out_dir / ("dins_%07d.jsonl" % offset)
        if limit is not None or not dest.exists():
            page = http.get_json(
                LAYER,
                params={
                    "where": "1=1",
                    "outFields": "*",
                    "orderByFields": "OBJECTID",
                    "resultOffset": offset,
                    "resultRecordCount": n,
                    "returnGeometry": "false",
                    "f": "json",
                },
                timeout=120,
            )
            feats = [f["attributes"] for f in page.get("features", [])]
            dest.write_text("".join(json.dumps(a) + "\n" for a in feats), encoding="utf-8")
            records += len(feats)
            if not feats:
                break
        files.append(str(dest))
        offset += n
    return {"files": files, "records": records, "notes": "total %d structures in the merged DINS layer" % total}
