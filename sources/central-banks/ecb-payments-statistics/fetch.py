"""Fetch ecb-payments-statistics: ECB/Eurosystem retail payment statistics (ECB Data Portal flows PAY, PCN, PCP, PCT, PDD, PEM, PIS, PLB, PMC, PPC, PTN, PTT).

ECB Data Portal SDMX 2.1 REST API (keyless): one CSV per dataflow per 5-year window of TIME_PERIOD.
  out_dir/<FLOW>/<FLOW>_<start>-<end>.csv   (header + one row per observation, with series titles)
  out_dir/dataflows.xml                     dataflow catalogue (ids and names)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: every dataflow, newest window only, first N*20 kB of the CSV
  limit=None -> every dataflow, every window back to 1990 (resumable: existing files are skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://data-api.ecb.europa.eu/service/data/%s"
FLOWS = ["PAY", "PCN", "PCP", "PCT", "PDD", "PEM", "PIS", "PLB", "PMC", "PPC", "PTN", "PTT"]
START = 1990
STEP = 5


def _windows():
    now = dt.date.today().year
    ends = list(range(now + 1, START, -STEP))
    return [(e - STEP + 1, e) for e in ends]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    cat = out_dir / "dataflows.xml"
    if not cat.exists():
        http.download("https://data-api.ecb.europa.eu/service/dataflow/ECB", cat)
    files.append(str(cat))
    wins = _windows()
    if limit is not None:
        wins = wins[:1]
    for flow in FLOWS:
        (out_dir / flow).mkdir(exist_ok=True)
        for a, b in wins:
            dest = out_dir / flow / ("%s_%d-%d.csv" % (flow, a, b))
            if dest.exists() and limit is None:
                files.append(str(dest))
                continue
            url = BASE % flow
            params = {"format": "csvdata", "startPeriod": str(a), "endPeriod": str(b)}
            try:
                if limit is None:
                    http.download(url, dest, params=params, timeout=600)
                else:
                    http.download(url, dest, params=params, max_bytes=limit * 20000, resume=False)
            except http.FetchError as e:
                if e.status == 404:  # no observations in this window
                    continue
                raise
            files.append(str(dest))
            rows += max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": rows, "notes": "dataflows %s; sample mode keeps the newest window truncated" % ",".join(FLOWS)}
