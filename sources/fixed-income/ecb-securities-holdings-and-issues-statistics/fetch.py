"""Fetch ecb-securities-holdings-and-issues-statistics: ECB Data Portal (SDMX 2.1 REST, keyless) securities statistics.

  SHSS  Securities Holdings Statistics by Sector: who holds euro-area and foreign debt securities, listed shares and
        fund shares (holder country and sector x issuer country and sector, market value, nominal, transactions),
        quarterly since 2021 in this series, about 340k observations per year
  CSEC  Centralised Securities Database statistics: debt securities issued by euro-area residents (stocks,
        transactions, issuance, redemptions by issuer sector, maturity, currency, country), monthly since 1989
Endpoint: https://data-api.ecb.europa.eu/service/data/<flow>?startPeriod=YYYY&endPeriod=YYYY&format=csvdata
detail=dataonly drops the long per-row title and attribute columns (about 80% of the bytes; the codes are
explained by the ECB codelists). Chunked by calendar year because the flows are very large (SHSS ~0.25 GB,
CSEC ~6.5 GB in this form).

fetch(out_dir, limit=None)
  limit=N    -> sample: the N most recent year-chunks (alternating SHSS and CSEC), each cut at about 2 MB
  limit=None -> every year chunk of both flows in full (about 7 GB), resumable (existing files skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

API = "https://data-api.ecb.europa.eu/service/data/"
SAMPLE_CAP = 2_000_000
FIRST_YEAR = {"SHSS": 2021, "CSEC": 1989}


def _jobs():
    this = dt.date.today().year
    shss = [("SHSS", y) for y in range(this, FIRST_YEAR["SHSS"] - 1, -1)]
    csec = [("CSEC", y) for y in range(this, FIRST_YEAR["CSEC"] - 1, -1)]
    jobs = []
    for i in range(max(len(shss), len(csec))):
        if i < len(shss):
            jobs.append(shss[i])
        if i < len(csec):
            jobs.append(csec[i])
    return jobs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = _jobs() if limit is None else _jobs()[:limit]
    files, lines = [], 0
    for flow, year in jobs:
        dest = out_dir / flow / ("%s_%d.csv" % (flow, year))
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            resp = http.get(
                API + flow,
                params={"startPeriod": str(year), "endPeriod": str(year), "format": "csvdata", "detail": "dataonly"},
                headers={"Accept": "text/csv"},
                max_bytes=SAMPLE_CAP if limit is not None else None,
                timeout=900,
            )
            body = resp.content
            if limit is not None and resp.truncated:
                body = body[: body.rfind(b"\n") + 1]
            if not body.startswith(b"KEY"):
                continue  # empty window
            dest.write_bytes(body)
        files.append(str(dest))
        lines += max(0, sum(1 for _ in open(dest, "rb")) - 1)
    return {"files": files, "records": lines, "notes": "%d chunks; sample chunks are truncated at 2 MB" % len(files)}
