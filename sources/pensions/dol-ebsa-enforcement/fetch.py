"""Fetch dol-ebsa-enforcement: EBSA Form 5500 filing enforcement cases (OCATS), via the DOL Open Data API.

GET https://api.dol.gov/v4/get/EBSA/ocats/json?limit=N&offset=M   (header/param X-API-KEY, free key)
Returns closed EBSA cases with penalty assessments since 2000 (about 7k rows). Paged by limit/offset.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows
  limit=None -> every row, paged 5000 at a time, saved as JSON lines
"""

import json
from pathlib import Path

from ofd import config, http

URL = "https://api.dol.gov/v4/get/EBSA/ocats/json"
PAGE = 5000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    key = config.require("DOL_API_KEY", "Free key: register at https://dataportal.dol.gov/registration, then add DOL_API_KEY to .env")
    dest = out_dir / "ebsa_ocats.jsonl"
    n, offset = 0, 0
    with open(dest, "w", encoding="utf-8") as fh:
        while limit is None or n < limit:
            size = PAGE if limit is None else min(PAGE, limit - n)
            data = http.get_json(URL, params={"limit": size, "offset": offset}, headers={"X-API-KEY": key})
            rows = data.get("data") if isinstance(data, dict) else data
            if not rows:
                break
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += len(rows)
            offset += len(rows)
            if len(rows) < size:
                break
    return {"files": [str(dest)], "records": n, "notes": "%d rows" % n}
