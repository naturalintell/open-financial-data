"""Fetch sec-financial-statement-and-notes: DERA Financial Statement and Notes data sets (full XBRL incl. footnote text).

Quarterly zips (2009 Q1 - 2025 Q3): {yyyy}q{q}_notes.zip; monthly zips from 2025-10: {yyyy}_{mm}_notes.zip.
2010 Q1-Q3 have odd names (2010q1_notes_1.zip, 2010q2_notes_0.zip, 2010q3_notes_0.zip). Tables: sub, tag, dim,
num, txt (the footnote text blocks), ren, pre, cal. Tab-delimited. Total about 26 GB zipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest published period, first N rows of each table, via HTTP Range
  limit=None -> every period's zip, saved as-is (resumable)
"""

import datetime as dt
import io
from pathlib import Path

from ofd import http

BASE = "https://www.sec.gov/files/dera/data/financial-statement-notes-data-sets/"
ODD = {(2010, 1): "2010q1_notes_1.zip", (2010, 2): "2010q2_notes_0.zip", (2010, 3): "2010q3_notes_0.zip"}
MONTHLY_FROM = (2025, 10)


def _names_newest_first():
    today = dt.date.today()
    y, m = today.year, today.month
    while (y, m) >= MONTHLY_FROM:
        yield "%d_%02d_notes.zip" % (y, m)
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    y, q = 2025, 3
    while (y, q) >= (2009, 1):
        yield ODD.get((y, q), "%dq%d_notes.zip" % (y, q))
        q -= 1
        if q == 0:
            y, q = y - 1, 4


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, periods = [], 0, 0
    for fname in _names_newest_first():
        url = BASE + fname
        try:
            if limit is None:
                dest = out_dir / fname
                if not dest.exists():
                    http.download(url, dest)
                files.append(str(dest))
                periods += 1
                continue
            z = http.open_remote_zip(url)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        for name in z.namelist():
            if not name.lower().endswith((".tsv", ".txt")):
                continue
            dest = out_dir / fname.replace(".zip", "") / Path(name).name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                    if i > limit:
                        break
                    fh.write(line)
                    rows += 1
            files.append(str(dest))
        periods += 1
        break
    return {"files": files[:20], "records": rows, "notes": "%d period(s)" % periods}
