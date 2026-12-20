"""Fetch us-tax-court-opinions: United States Tax Court opinions (T.C., Memorandum, Summary opinions).

Uses the keyless public API behind the Tax Court's DAWSON portal, the same one the Free Law Project's
juriscraper (BSD-2-Clause) scraper `federal_special/tax.py` uses:
  GET {BASE}/opinion-search?dateRange=customDates&startDate=MM/DD/YYYY&endDate=MM/DD/YYYY&opinionTypes=MOP,SOP,TCOP
      -> {"results": [...]}  (at most 100 rows per call, so windows are split when full)
  GET {BASE}/{docketNumber}/{docketEntryId}/public-document-download-url -> {"url": <presigned S3 PDF>}
BASE is public-api-green.dawson.ustaxcourt.gov/public-api; the court flips between "green" and "blue"
deployments, so blue is tried when green does not answer.

  limit=N    -> sample mode: the N newest opinions (metadata + PDF)
  limit=None -> every window from 1986-05-01 to today, metadata in meta/YYYY-MM.jsonl and every PDF
                in pdf/ (resumable: existing PDFs and month files skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

BASES = ["https://public-api-green.dawson.ustaxcourt.gov/public-api", "https://public-api-blue.dawson.ustaxcourt.gov/public-api"]
FIRST = dt.date(1986, 5, 1)
TYPES = "MOP,SOP,TCOP"
_base = [None]


def _get(path, params=None):
    last = None
    for b in [_base[0]] if _base[0] else BASES:
        try:
            r = http.get_json(b + path, params=params, retries=2)
            _base[0] = b
            return r
        except http.FetchError as e:
            last = e
    _base[0] = None
    raise last


def _window(start, end):
    """Opinions filed between two dates inclusive; splits the window if the 100-row cap is hit."""
    res = _get(
        "/opinion-search",
        {"dateRange": "customDates", "startDate": start.strftime("%m/%d/%Y"), "endDate": end.strftime("%m/%d/%Y"), "opinionTypes": TYPES},
    ).get("results", [])
    if len(res) >= 100 and start < end:
        mid = start + (end - start) // 2
        return _window(start, mid) + _window(mid + dt.timedelta(days=1), end)
    return res


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(exist_ok=True)
    files, n, nbytes = [], 0, 0
    end = dt.date.today()
    step = dt.timedelta(days=10)
    while end >= FIRST and (limit is None or n < limit):
        start = max(FIRST, end - step + dt.timedelta(days=1))
        rows = sorted(_window(start, end), key=lambda r: r["filingDate"], reverse=True)
        if limit is not None:
            rows = rows[: limit - n]
        if rows:
            meta = out_dir / "meta" / ("%s_%s.jsonl" % (start.isoformat(), end.isoformat()))
            meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            files.append(str(meta))
        for r in rows:
            dest = out_dir / "pdf" / ("%s.pdf" % r["docketEntryId"])  # consolidated cases share one document
            if not dest.exists():
                url = _get("/%s/%s/public-document-download-url" % (r["docketNumber"], r["docketEntryId"]))["url"]
                nbytes += http.download(url, dest, retries=2, resume=False)["bytes"]
            files.append(str(dest))
            n += 1
        end = start - dt.timedelta(days=1)
    return {"files": files, "records": n, "notes": "%d opinions, %d new PDF bytes" % (n, nbytes)}
