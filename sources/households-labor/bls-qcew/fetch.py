"""Fetch bls-qcew: BLS Quarterly Census of Employment and Wages, the national singlefile CSVs.

Every year 1990-present has two zips on data.bls.gov:
  {y}_qtrly_singlefile.zip   quarterly establishments / employment (3 months) / wages per area x ownership x industry x size
  {y}_annual_singlefile.zip  annual averages of the same cells
Each zip holds one CSV (~0.5 to 2.5 GB uncompressed).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N data rows of the newest quarterly singlefile, read through HTTP Range
                (the zip is never downloaded in full)
  limit=None -> every quarterly and annual singlefile zip 1990..latest, saved as-is (resumable: existing zips skipped)
"""

import datetime as dt
import io
from pathlib import Path

from ofd import http

BASE = "https://data.bls.gov/cew/data/files/%d/csv/%d_%s_singlefile.zip"
FIRST_YEAR = 1990
KINDS = ("qtrly", "annual")


def _years_newest_first():
    return range(dt.date.today().year, FIRST_YEAR - 1, -1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, n = [], 0, 0
    for y in _years_newest_first():
        for kind in KINDS if limit is None else ("qtrly",):
            url = BASE % (y, y, kind)
            try:
                if limit is None:
                    dest = out_dir / ("%d_%s_singlefile.zip" % (y, kind))
                    if not dest.exists():
                        http.download(url, dest)
                    files.append(str(dest))
                    n += 1
                    continue
                z = http.open_remote_zip(url)
            except http.FetchError as e:
                if e.status in (403, 404):  # year not published yet
                    continue
                raise
            member = [m for m in z.namelist() if m.lower().endswith(".csv")][0]
            dest = out_dir / ("%d_%s_sample.csv" % (y, kind))
            with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                    if i > limit:  # header + limit rows
                        break
                    fh.write(line)
                    rows += 1
            files.append(str(dest))
            n += 1
        if limit is not None and n:
            break
    return {"files": files[:20], "records": rows, "notes": "%d file(s)" % n}
