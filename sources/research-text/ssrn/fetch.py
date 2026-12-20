"""Fetch ssrn: SSRN abstract-level metadata through Crossref (DOI prefix 10.2139), NOT from ssrn.com.

papers.ssrn.com answers scripted clients with HTTP 403 (bot challenge) and SSRN's terms of use prohibit automated
downloading, so SSRN itself is never contacted. Every SSRN paper has a DOI 10.2139/ssrn.<id> registered with Crossref, whose
public REST API (keyless, CC0 metadata) returns title, authors, abstract (for about half), dates, licence and references.
Full-text PDFs are NOT obtainable this way (that part stays blocked: see licence notes).

fetch(out_dir, limit=None)
  limit=N  -> sample: the first N works of the newest publication month
  limit=None -> every publication month from now back to 1990, then everything earlier, cursor-paged (1000 per request) in
              each month window; resumable per window (done-<window>.marker; cursors expire after ~5 minutes, an
              interrupted window is redone). Works with no publication date are not reachable by date filters (small).
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://api.crossref.org/works"
FILTER = "prefix:10.2139"
SELECT = "DOI,title,container-title,abstract,author,issued,created,type,subject,license,is-referenced-by-count,references-count,URL"
FIRST_YEAR = 1990


def _windows():
    today = dt.date.today()
    y, m = today.year, today.month
    while y >= FIRST_YEAR:
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        last = (dt.date(ny, nm, 1) - dt.timedelta(days=1)).day
        yield "%04d-%02d" % (y, m), "%04d-%02d-01" % (y, m), "%04d-%02d-%02d" % (y, m, last)
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    yield "pre%d" % FIRST_YEAR, None, "%d-12-31" % (FIRST_YEAR - 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    files = []
    for name, start, end in _windows():
        marker = out_dir / ("done-%s.marker" % name)
        if marker.exists():
            continue
        flt = FILTER + (",from-pub-date:" + start if start else "") + ",until-pub-date:" + end
        cursor, page, wn, complete = "*", 0, 0, False
        while True:
            rows = 1000 if limit is None else min(1000, limit - n)
            m = http.get_json(API, params={"filter": flt, "rows": rows, "cursor": cursor, "select": SELECT}, timeout=180)["message"]
            items = m.get("items") or []
            if not items:
                complete = True
                break
            dest = out_dir / ("works-%s-%04d.jsonl" % (name, page))
            dest.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
            files.append(str(dest))
            page += 1
            n += len(items)
            wn += len(items)
            cursor = m["next-cursor"]
            if limit is not None and n >= limit:
                break
        if complete and limit is None:
            marker.write_text(str(wn))
        if limit is not None and n >= limit:
            break
    return {"files": files[:20], "records": n, "notes": "%d SSRN works via Crossref prefix 10.2139 (ssrn.com not contacted)" % n}
