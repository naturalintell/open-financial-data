"""Fetch miso-market-reports: MISO (Midcontinent ISO) public market reports.

MISO posts daily CSV market reports at https://docs.misoenergy.org/marketreports/{YYYYMMDD}_{report}.csv
without authentication. Reports fetched (all hourly prices for every pricing node, interface and load zone):
  da_expost_lmp       day-ahead ex-post locational marginal prices (LMP, MCC, MLC by node, HE1-HE24)
  da_exante_lmp       day-ahead ex-ante LMPs
  rt_lmp_final        real-time final LMPs (hourly integrated)
  asm_expost_damcp    day-ahead ex-post ancillary services market clearing prices (reserves, regulation)
Files exist for dates from about 2023-01 (older days return 404); a report title and blank lines precede
the header row in each CSV. Other MISO reports under the same path (rt 5-minute LMPs, offers, fuel mix,
load) can be added by name.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest days of every report (files are 0.7 to 1.3 MB)
  limit=None -> every day back until 60 consecutive days are missing (about 1,440 days x 4 reports, resumable)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://docs.misoenergy.org/marketreports/"
REPORTS = ["da_expost_lmp", "da_exante_lmp", "rt_lmp_final", "asm_expost_damcp"]
MAX_MISSING = 60


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    last = dt.date.today() - dt.timedelta(days=1)
    for rep in REPORTS:
        day, got, missing = last, 0, 0
        while (limit is None or got < limit) and missing < MAX_MISSING:
            name = "%s_%s.csv" % (day.strftime("%Y%m%d"), rep)
            dest = out_dir / rep / name
            if dest.exists():
                ok = True
            else:
                try:
                    http.download(BASE + name, dest, retries=2)
                    ok = True
                except http.FetchError as e:
                    if e.status not in (403, 404):
                        raise
                    ok = False
            if ok:
                files.append(str(dest))
                nbytes += dest.stat().st_size
                got += 1
                missing = 0
            else:
                missing += 1
            day -= dt.timedelta(days=1)
    return {"files": files[:40], "records": len(files), "notes": "%d daily files, %d bytes" % (len(files), nbytes)}
