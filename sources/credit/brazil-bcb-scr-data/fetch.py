"""Fetch brazil-bcb-scr-data: Banco Central do Brasil SCR.data, monthly credit-operations statistics (2012-present).

The central bank's Credit Information System (SCR) publishes, one month after close, aggregated
statistics of every credit operation in Brazil: by state (uf), borrower type (PF/PJ), segment, CNAE
occupation/industry, size, credit modality and sub-modality, funding origin and index; with number of
operations, portfolio by maturity bucket, overdue amounts, non-performing portfolio and problem assets.
Version 2 files: https://www.bcb.gov.br/pda/desig/scrdata_{YEAR}.zip (one CSV per month, ';' separated,
~100 MB each). Version 1 (planilha_{YEAR}.zip) stopped at June 2025.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the newest month in the newest year zip, read via HTTP Range
  limit=None -> every yearly zip 2012..current, saved as-is (resumable; ~2 GB compressed, ~13 GB of CSV)
"""

import datetime as dt
import io
from pathlib import Path

from ofd import http

URL = "https://www.bcb.gov.br/pda/desig/scrdata_%d.zip"
FIRST_YEAR = 2012


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for y in range(dt.date.today().year, FIRST_YEAR - 1, -1):
        url = URL % y
        try:
            if limit is None:
                dest = out_dir / ("scrdata_%d.zip" % y)
                if not dest.exists():
                    http.download(url, dest, timeout=600)
                files.append(str(dest))
                continue
            z = http.open_remote_zip(url)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        member = sorted(i.filename for i in z.infolist() if i.filename.endswith(".csv"))[-1]
        dest = out_dir / (Path(member).stem + "_sample.csv")
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8-sig", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1
        return {"files": [str(dest)], "records": max(rows - 1, 0), "notes": "head of %s in %d zip" % (member, y)}
    return {"files": files, "records": 0, "notes": "%d yearly zips" % len(files)}
