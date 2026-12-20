"""Fetch census-economic-indicators: Census Bureau Economic Indicator time series, bulk "mf" files.

https://www.census.gov/econ_datasets/ lists one zip per programme, served by
  https://www.census.gov/econ_getzippedfile/?programCode=<CODE>
Each zip holds <CODE>-mf.csv (every series: category, data type, geography, period, value, error)
plus a README. Programmes: MARTS, MRTS, MRTSADV, MWTS, MWTSADV, M3, M3ADV, MTIS, FTD, FTDADV, RESCONST, RESSALES, VIP,
HV, BFS, MHS, MHS2, QFR, QSS, QTAX, QPR.

The api.census.gov/data/timeseries/eits endpoint now answers "missing key" without a key, so the bulk route is used.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N programmes
  limit=None -> every programme, resumable (existing zips are skipped)
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.census.gov/econ_datasets/"
ZIP = "https://www.census.gov/econ_getzippedfile/"
FALLBACK = [
    "MARTS",
    "MRTS",
    "MRTSADV",
    "MWTS",
    "MWTSADV",
    "M3",
    "M3ADV",
    "MTIS",
    "FTD",
    "FTDADV",
    "RESCONST",
    "RESSALES",
    "VIP",
    "HV",
    "BFS",
    "MHS",
    "MHS2",
    "QFR",
    "QSS",
    "QTAX",
    "QPR",
]


def programmes():
    try:
        found = re.findall(r"programCode=([A-Z0-9]+)", http.get_text(INDEX, retries=1))
        out = []
        for p in found:
            if p not in out:
                out.append(p)
        return out or FALLBACK
    except http.FetchError:
        return FALLBACK


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    progs = programmes()
    if limit is not None:
        progs = progs[:limit]
    files, total = [], 0
    for p in progs:
        dest = out_dir / ("%s.zip" % p)
        if not dest.exists():
            http.download(ZIP, dest, params={"programCode": p})
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d programme zips, %.1f MB" % (len(files), total / 1e6)}
