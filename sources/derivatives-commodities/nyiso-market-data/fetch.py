"""Fetch nyiso-market-data: New York ISO (NYISO) public market and operations data (MIS public CSV archive).

NYISO publishes daily CSV reports for its electricity markets and bundles each month into a zip:
  http://mis.nyiso.com/public/csv/{report}/{YYYYMM}01{report}[_zone|_gen]_csv.zip
Reports fetched here (all keyless):
  damlbmp_zone, damlbmp_gen   day-ahead locational based marginal prices by load zone / generator (2001-)
  rtlbmp_zone, rtlbmp_gen     real-time 5-minute LBMPs by zone / generator (2001-)
  pal, palIntegrated          actual integrated and instantaneous load by zone
  isolf                       ISO load forecast
  outSched                    scheduled outages
  rtfuelmix                   real-time generation by fuel
  ExternalLimitsFlows         interface limits and flows (interchange with neighbouring regions)
  lfweather                   weather forecast used in load forecasting
Months with no file (a report that started later) return 404 and are skipped; a report stops after 48 consecutive missing months once it has found data.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest monthly zips of every report (files are small; saved as-is)
  limit=None -> every month from 2001-01 for every report (about 3,300 zips, resumable)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "http://mis.nyiso.com/public/csv/"
# (report folder, file stem as it appears in the name)
REPORTS = [
    ("damlbmp", "damlbmp_zone"),
    ("damlbmp", "damlbmp_gen"),
    ("rtlbmp", "rtlbmp_zone"),
    ("rtlbmp", "rtlbmp_gen"),
    ("pal", "pal"),
    ("palIntegrated", "palIntegrated"),
    ("isolf", "isolf"),
    ("outSched", "outSched"),
    ("rtfuelmix", "rtfuelmix"),
    ("ExternalLimitsFlows", "ExternalLimitsFlows"),
    ("lfweather", "lfweather"),
]
START = dt.date(2001, 1, 1)


def _months_newest_first():
    today = dt.date.today()
    y, m = today.year, today.month
    while (y, m) >= (START.year, START.month):
        yield y, m
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes, missing = [], 0, 0
    for folder, stem in REPORTS:
        got, run = 0, 0  # run = consecutive months without a file for this report
        for y, m in _months_newest_first():
            if limit is not None and got >= limit:
                break
            name = "%04d%02d01%s_csv.zip" % (y, m, stem)
            dest = out_dir / stem / name
            if not dest.exists():
                try:
                    http.download(BASE + folder + "/" + name, dest, retries=2)
                except http.FetchError as e:
                    if e.status == 404:
                        missing += 1
                        run += 1
                        if run > 48 and got > 0:  # the report starts later than 2001; older months are all 404
                            break
                        continue
                    raise
            run = 0
            files.append(str(dest))
            nbytes += dest.stat().st_size
            got += 1
    return {
        "files": files[:40],
        "records": len(files),
        "notes": "%d monthly zips, %d bytes, %d months without a file" % (len(files), nbytes, missing),
    }
