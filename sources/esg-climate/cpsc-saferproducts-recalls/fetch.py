"""Fetch cpsc-saferproducts-recalls: US CPSC product recalls (SaferProducts.gov Recall REST service).

Keyless JSON service: /RestWebServices/Recall?format=json&RecallDateStart=..&RecallDateEnd=.. returns full recall
records (title, description, hazard, remedy, manufacturers, retailers, importers, units, injuries, UPC, URLs).
One file per year, 1973 to current year.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: walk years from the current one backwards until about N recalls are saved
  limit=None -> every year since 1973 (finished years are skipped, current year is always refreshed)
"""

import datetime
import json
from pathlib import Path

from ofd import http

URL = "https://www.saferproducts.gov/RestWebServices/Recall"
FIRST_YEAR = 1973


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = datetime.date.today().year
    files, total = [], 0
    for year in range(this_year, FIRST_YEAR - 1, -1):
        dest = out_dir / ("recalls_%d.json" % year)
        if dest.exists() and year != this_year:
            n = len(json.loads(dest.read_text(encoding="utf-8")))
        else:
            data = http.get_json(
                URL, params={"format": "json", "RecallDateStart": "%d-01-01" % year, "RecallDateEnd": "%d-12-31" % year}, timeout=180
            )
            if limit is not None and len(data) > limit - total:
                data = data[: max(1, limit - total)]
            dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            n = len(data)
        files.append(str(dest))
        total += n
        if limit is not None and total >= limit:
            break
    return {"files": files, "records": total, "notes": "one JSON array per recall year (descending from current year)"}
