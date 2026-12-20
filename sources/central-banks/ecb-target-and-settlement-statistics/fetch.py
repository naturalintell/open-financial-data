"""Fetch ecb-target-and-settlement-statistics: ECB payment and securities settlement system statistics (ECB Data Portal flows PSS, PSN, PST, SSP, SST, TGB, CCP).

ECB Data Portal SDMX 2.1 REST API (keyless): one CSV per dataflow per 5-year window of TIME_PERIOD.
  out_dir/<FLOW>/<FLOW>_<start>-<end>.csv   (header + one row per observation, with series titles)
  out_dir/dataflows.xml                     dataflow catalogue (ids and names)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: every dataflow, newest non-empty window only, latest observation per series, first N*20 kB of the CSV
  limit=None -> every dataflow, every window back to 1990 (resumable: existing files are skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://data-api.ecb.europa.eu/service/data/%s"
FLOWS = ["PSS", "PSN", "PST", "SSP", "SST", "TGB", "CCP"]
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
    for flow in FLOWS:
        (out_dir / flow).mkdir(exist_ok=True)
        got = False
        for a, b in wins:
            if limit is not None and got:
                break  # sample mode: newest window that actually holds data (PSS ends in 2022)
            dest = out_dir / flow / ("%s_%d-%d.csv" % (flow, a, b))
            if dest.exists() and limit is None:
                files.append(str(dest))
                continue
            url = BASE % flow
            params = {"format": "csvdata", "startPeriod": str(a), "endPeriod": str(b)}
            if limit is not None:
                params["lastNObservations"] = 1  # the server answers far faster when asked for the latest observation only
            try:
                if limit is None:
                    http.download(url, dest, params=params, timeout=600)
                else:
                    http.download(url, dest, params=params, max_bytes=limit * 20000, resume=False, timeout=300)
            except http.FetchError as e:
                if e.status == 404:  # no observations in this window
                    continue
                raise
            if dest.stat().st_size == 0:
                if limit is not None:
                    dest.unlink()
                    continue
            else:
                got = True
            files.append(str(dest))
            rows += max(0, dest.read_bytes().count(b"\n") - 1)
    return {"files": files, "records": rows, "notes": "dataflows %s; sample mode keeps the newest window truncated" % ",".join(FLOWS)}
