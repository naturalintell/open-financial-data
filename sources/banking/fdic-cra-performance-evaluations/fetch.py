"""Fetch fdic-cra-performance-evaluations: FDIC CRA ratings and public performance evaluations (state nonmember banks).

crapes.fdic.gov (CRAPES) is an Angular app over a keyless JSON API. POST /api/getSearchResults with
{"release": "YYYY-M-D:YYYY-M-D"} returns up to 500 rating rows for that public-release window (cert, publication date,
bank, city, state, rating, asset size, exam type, component ratings, SYS_EXTRN_FILE_ID). The evaluation PDF is at
/publish/<SYS_EXTRN_FILE_ID>, e.g. /publish/2026/23623_260408.PDF. Monthly windows stay under the 500-row cap
(largest observed month: 263 rows).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest evaluations (JSON rows for the months touched, plus the PDFs)
  limit=None -> every month from FIRST_YEAR to now, every PDF (resumable: existing PDFs skipped)
"""

import calendar
import datetime
import json
from pathlib import Path

from ofd import http

API = "https://crapes.fdic.gov/api/getSearchResults"
PDF = "https://crapes.fdic.gov/publish/"
FIRST_YEAR = 1990


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    (out_dir / "rows").mkdir(exist_ok=True)
    today = datetime.date.today()
    files, n, n_rows, missing = [], 0, 0, 0
    y, m = today.year, today.month
    while y >= FIRST_YEAR:
        window = "%d-%d-1:%d-%d-%d" % (y, m, y, m, calendar.monthrange(y, m)[1])
        resp = http.request(API, json_body={"release": window})
        rows = (resp.json() or {}).get("data") or []
        n_rows += len(rows)
        if len(rows) >= 500:
            raise RuntimeError("window %s hit the 500-row cap; split it by state" % window)
        rpath = out_dir / "rows" / ("%d-%02d.json" % (y, m))
        rpath.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        files.append(str(rpath))
        for r in sorted(rows, key=lambda r: r.get("EXM_CRA_PUB_DTE", ""), reverse=True):
            fid = r.get("SYS_EXTRN_FILE_ID")
            if not fid:
                continue
            dest = out_dir / "pdf" / fid.replace("/", "_")
            if not dest.exists():
                try:
                    http.download(PDF + fid, dest, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404, 500):
                        missing += 1
                        continue
                    raise
                if not dest.read_bytes()[:5] == b"%PDF-":
                    dest.unlink()
                    missing += 1
                    continue
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample: %d PDFs, %d rating rows read" % (n, n_rows)}
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return {"files": files, "records": n, "notes": "%d PDFs, %d rating rows, %d rows without a retrievable PDF" % (n, n_rows, missing)}
