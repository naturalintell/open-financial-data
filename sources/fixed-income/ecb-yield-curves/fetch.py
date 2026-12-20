"""Fetch ecb-yield-curves: ECB Data Portal (SDMX 2.1 REST, keyless) euro-area yield curves and securities issues.

  YC   euro area government bond yield curves (spot, instantaneous forward, par; AAA and all issuers;
       Svensson/Nelson-Siegel parameters; maturities 3M-30Y; daily from 2004-09-06). ~27 MB CSV per month.
  SEC  securities issues statistics (issues, redemptions, outstanding amounts of debt securities and
       listed shares by issuer sector, maturity, currency, country), ~100 MB CSV per year since 1990s.
Endpoint: https://data-api.ecb.europa.eu/service/data/<flow>?startPeriod=..&endPeriod=..&format=csvdata

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest chunks (months for YC, years for SEC, interleaved), each cut at about 2 MB
  limit=None -> every chunk in full, resumable (one file per chunk, existing files skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

API = "https://data-api.ecb.europa.eu/service/data/"
SAMPLE_CAP = 2_000_000


def _jobs():
    today = dt.date.today()
    yc, sec = [], []
    y, m = today.year, today.month
    while (y, m) >= (2004, 9):
        yc.append(
            (
                "YC",
                "%04d-%02d" % (y, m),
                "%04d-%02d-01" % (y, m),
                "%04d-%02d-%02d" % (y, m, 31 if m in (1, 3, 5, 7, 8, 10, 12) else 30 if m != 2 else 29),
            )
        )
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    for yy in range(2022, 1989, -1):  # the SEC flow has no observations after 2022 (it was frozen)
        sec.append(("SEC", "%04d" % yy, "%04d-01" % yy, "%04d-12" % yy))
    jobs = []
    for a, b in zip(yc, sec + [None] * len(yc)):
        jobs.append(a)
        if b:
            jobs.append(b)
    jobs += sec[len(yc) :]
    return jobs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = _jobs() if limit is None else _jobs()[:limit]
    files, lines = [], 0
    for flow, label, start, end in jobs:
        dest = out_dir / flow / ("%s_%s.csv" % (flow, label))
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            resp = http.get(
                API + flow,
                params={"startPeriod": start, "endPeriod": end, "format": "csvdata"},
                headers={"Accept": "text/csv"},
                max_bytes=SAMPLE_CAP if limit is not None else None,
                timeout=300,
            )
            body = resp.content
            if limit is not None and resp.truncated:
                body = body[: body.rfind(b"\n") + 1]
            if not body.startswith(b"KEY"):
                continue  # empty window (no observations)
            dest.write_bytes(body)
        files.append(str(dest))
        lines += max(0, sum(1 for _ in open(dest, "rb")) - 1)
    return {"files": files, "records": lines, "notes": "%d chunks; sample chunks are truncated at 2 MB" % len(files)}
