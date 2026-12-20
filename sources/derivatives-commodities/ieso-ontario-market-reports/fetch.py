"""Fetch ieso-ontario-market-reports: IESO (Ontario) public market reports.

https://reports-public.ieso.ca/public/ is an Apache directory tree, one folder per report, keyless. Each folder
lists dated files (PUB_<Report>_<YYYYMMDD>.csv, hourly variants with a trailing hour, _vN revisions). The fetcher
parses the directory listings and downloads the latest (non-revision) file of each date. Reports fetched:
  DAHourlyEnergyLMP       day-ahead hourly nodal LMPs (energy, loss, congestion) for every pricing location
  PredispHourlyEnergyLMP  pre-dispatch hourly nodal LMPs
  RealtimeEnergyLMP       real-time 5-minute nodal LMPs, one file per hour
  Demand                  yearly Ontario and market demand (hourly), 2002-present
The server keeps only about the last 90 days of the daily and hourly price reports, so a scheduled crawl is needed
to build history; the yearly Demand file covers the whole period.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest files of each report
  limit=None -> every file currently listed for each report (resumable by file name)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://reports-public.ieso.ca/public/"
REPORTS = ["DAHourlyEnergyLMP", "PredispHourlyEnergyLMP", "RealtimeEnergyLMP", "Demand"]
ROW = re.compile(r'href="(PUB_[^"]+\.csv)">')
REVISION = re.compile(r"_v\d+\.csv$")


def _listing(report):
    html = http.get_text(BASE + report + "/", retries=3, timeout=120)
    names = [n for n in ROW.findall(html) if not REVISION.search(n)]
    return sorted(set(names))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for rep in REPORTS:
        names = _listing(rep)
        # undated PUB_<Report>.csv is a rolling "latest" copy; keep dated files
        dated = [n for n in names if re.search(r"_\d{4,}", n)]
        dated.sort(reverse=True)
        if limit:
            dated = dated[:limit]
        for n in dated:
            dest = out_dir / rep / n
            if not (dest.exists() and dest.stat().st_size > 0):
                http.download(BASE + rep + "/" + n, dest, retries=2)
            files.append(str(dest))
            nbytes += dest.stat().st_size
    return {"files": files[:40], "records": len(files), "notes": "%d files, %d bytes" % (len(files), nbytes)}
