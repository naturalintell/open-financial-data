"""Fetch ice-futures-europe-cot: ICE Futures Europe Commitments of Traders history.

ICE publishes one CSV per calendar year (2011 onward) in the CFTC disaggregated layout, covering
ICE Futures Europe contracts (Brent, Gasoil, WTI, UK natural gas, power, Robusta, White Sugar, Cocoa,
London wheat, emissions, Euribor...) both futures-only and futures-and-options combined, plus a legacy
file of LIFFE-era history. Weekly rows, one per contract per report date.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest yearly files (the in-progress year first)
  limit=None -> every yearly file 2011..current year plus LIFFE_COT_Hist.csv (resumable; the current year is refetched)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.ice.com/publicdocs/futures/COTHist%d.csv"
CURRENT = "https://www.ice.com/publicdocs/cot_report/automated/COTHist%d.csv"
LEGACY = "https://www.ice.com/publicdocs/futures/LIFFE_COT_Hist.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = dt.date.today().year
    jobs = []
    for y in range(this_year, 2010, -1):
        jobs.append((y, CURRENT % y if y == this_year else BASE % y, "COTHist%d.csv" % y))
    jobs.append((0, LEGACY, "LIFFE_COT_Hist.csv"))
    if limit is not None:
        jobs = jobs[:limit]
    files, rows = [], 0
    for y, url, name in jobs:
        dest = out_dir / name
        if not (dest.exists() and y not in (this_year,) and dest.stat().st_size > 0):
            try:
                http.download(url, dest, retries=2)
            except http.FetchError as e:
                if y == this_year and e.status == 404:  # year file not yet published in early January
                    try:
                        http.download(BASE % y, dest, retries=2)
                    except http.FetchError:
                        continue
                else:
                    raise
        files.append(str(dest))
        rows += max(sum(1 for _ in open(dest, "rb")) - 1, 0)
    return {"files": files, "records": rows, "notes": "%d files" % len(files)}
