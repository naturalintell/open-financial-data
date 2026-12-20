"""Fetch census-acs-pums: American Community Survey Public Use Microdata Sample, national CSV zips.

Per vintage and period (1-Year from 2007, 5-Year from 2009) the Census file server has
  csv_pus.zip  person records (one or two CSV members: psam_pusa.csv, psam_pusb.csv, ...)
  csv_hus.zip  housing-unit records (psam_husa.csv, ...)
  (plus per-state csv_pXX.zip / csv_hXX.zip, which are the same records split by state and are skipped here)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest 1-Year vintage, first N rows of the first person and housing CSV, read through
                HTTP Range from inside the remote zips
  limit=None -> every csv_pus.zip and csv_hus.zip for every 1-Year and 5-Year vintage, saved as-is (resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/acs/data/pums/"
FILES = ("csv_pus.zip", "csv_hus.zip")


def _vintages():
    """[(year, period)] newest first, from the directory listings."""
    years = sorted((int(y) for y in re.findall(r'<a href="(\d{4})/"', http.get_text(BASE))), reverse=True)
    out = []
    for y in years:
        if y < 2007:
            continue
        for period in ("1-Year", "5-Year"):
            try:
                names = re.findall(r'<a href="([^"?/][^"]*)"', http.get_text("%s%d/%s/" % (BASE, y, period), retries=1))
            except http.FetchError:
                continue
            if all(f in names for f in FILES):
                out.append((y, period))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    vintages = _vintages()
    if limit is not None:
        y, period = [v for v in vintages if v[1] == "1-Year"][0]
        for f in FILES:
            z = http.open_remote_zip("%s%d/%s/%s" % (BASE, y, period, f))
            member = [m for m in z.namelist() if m.lower().endswith(".csv")][0]
            dest = out_dir / ("%d_%s_%s" % (y, period, Path(member).name))
            with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                    if i > limit:
                        break
                    fh.write(line)
                    rows += 1
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "vintage %d %s" % (y, period)}
    for y, period in vintages:
        for f in FILES:
            dest = out_dir / str(y) / period / f
            if not dest.exists():
                http.download("%s%d/%s/%s" % (BASE, y, period, f), dest)
            files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d vintages, %d zips" % (len(vintages), len(files))}
