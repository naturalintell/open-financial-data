"""Fetch fed-survey-of-consumer-finances: Federal Reserve Survey of Consumer Finances public data (triennial, 1989-2025).

Files on https://www.federalreserve.gov/econres/files/ per survey year Y (1989, 1992, ... every third year):
  scfp{Y}excel.zip   summary extract: ~350 derived variables per household (net worth, assets, debt, income), CSV inside (all years)
  scf{Y}ascii.zip    full public dataset, space-delimited ASCII, 5 implicates per household (2001 onwards)
  codebk{Y}.txt      codebook with every question text and code (2001 onwards)
and the bulletin tables workbook scf{latest}_tables_public_nominal_historical.xlsx.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the newest summary-extract CSV (read through Range from the zip) and the first
                N lines of the newest codebook
  limit=None -> every year's summary zip, ascii zip, codebook, plus the historical tables workbook (resumable)
"""

import datetime as dt
import io
from pathlib import Path

from ofd import http

B = "https://www.federalreserve.gov/econres/files/"
FIRST = 1989


def _years_newest_first():
    y = dt.date.today().year
    ys = [v for v in range(FIRST, y + 1, 3)]
    return sorted(ys, reverse=True)


def _exists(url):
    return http.content_length(url) is not None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    years = [y for y in _years_newest_first() if _exists(B + "scfp%dexcel.zip" % y)]
    if limit is not None:
        y = years[0]
        z = http.open_remote_zip(B + "scfp%dexcel.zip" % y)
        member = [m for m in z.namelist() if m.lower().endswith(".csv")][0]
        dest = out_dir / member
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1
        files.append(str(dest))
        raw = http.get(B + "codebk%d.txt" % y, max_bytes=max(50_000, limit * 100)).content
        lines = raw.decode("latin-1").split("\n")[:limit]
        dest = out_dir / ("codebk%d_head.txt" % y)
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        return {"files": files, "records": rows, "notes": "survey year %d; %d survey years available" % (y, len(years))}
    n = 0
    for y in years:
        names = ["scfp%dexcel.zip" % y]
        if y >= 2001:
            names += ["scf%dascii.zip" % y, "codebk%d.txt" % y]
        for name in names:
            dest = out_dir / name
            if not dest.exists():
                http.download(B + name, dest)
            files.append(str(dest))
            n += 1
    wb = "scf%d_tables_public_nominal_historical.xlsx" % years[0]
    if _exists(B + wb):
        dest = out_dir / wb
        if not dest.exists():
            http.download(B + wb, dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files over %d survey years" % (n, len(years))}
