"""Fetch epa-campd-power-plant-emissions: EPA CAMPD (Clean Air Markets) continuous emissions monitoring bulk files.

Unit-level SO2, NOx, CO2 mass, heat input and gross load for every fossil power unit under the Acid Rain, CSAPR
and related programmes, 1995-present, as per-state-per-year CSVs served from api.epa.gov/easey/bulk-files (static
files, no key needed; the bulk-file *listing* endpoint needs a key and is not used, the names are predictable).

  emissions/daily/state/emissions-daily-YYYY-ST.csv     one row per unit per day (about 1-9 MB each)
  emissions/hourly/state/emissions-hourly-YYYY-ST.csv   one row per unit per hour (up to 250 MB each)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of Vermont 2023 daily and Vermont 2023 hourly
  limit=None -> every state x year, daily first then hourly (resumable; missing state-years are skipped)
"""

import datetime
from pathlib import Path

from ofd import http

BASE = "https://api.epa.gov/easey/bulk-files/emissions/%s/state/emissions-%s-%d-%s.csv"
STATES = (
    "al ak az ar ca co ct de dc fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc "
    "nd oh ok or pa pr ri sc sd tn tx ut vt va wa wv wi wy"
).split()
FIRST_YEAR = 1995


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        for kind in ("daily", "hourly"):
            r = http.get(BASE % (kind, kind, 2023, "vt"), max_bytes=limit * 250, timeout=120)
            data = r.content
            if r.truncated and b"\n" in data:
                data = data[: data.rfind(b"\n") + 1]
            dest = out_dir / ("emissions-%s-2023-vt_head.csv" % kind)
            dest.write_bytes(data)
            files.append(str(dest))
            rows += max(0, data.count(b"\n") - 1)
        return {"files": files, "records": rows, "notes": "Vermont 2023 daily and hourly, truncated"}
    last = datetime.date.today().year
    skipped = 0
    for kind in ("daily", "hourly"):
        for year in range(FIRST_YEAR, last + 1):
            for st in STATES:
                dest = out_dir / kind / ("emissions-%s-%d-%s.csv" % (kind, year, st))
                if dest.exists():
                    files.append(str(dest))
                    continue
                try:
                    http.download(BASE % (kind, kind, year, st), dest)
                    files.append(str(dest))
                except http.FetchError as e:
                    if e.status in (403, 404):
                        skipped += 1  # no units in that state-year, or not published
                        continue
                    raise
    return {"files": files[:20], "records": len(files), "notes": "%d files saved, %d state-years absent" % (len(files), skipped)}
