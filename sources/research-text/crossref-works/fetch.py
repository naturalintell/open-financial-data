"""Fetch crossref-works: Crossref REST API, scholarly works metadata with abstracts (all publishers, DOIs).

Official API https://api.crossref.org/works (no key; the anonymous 'public pool' is slower than the 'polite pool', and the polite
pool needs a contact email in the request, which this repo never sends). Deep paging uses cursor=*; 1000 rows per request.
Records carry DOI, title, container-title, abstract (JATS XML, when the publisher deposited it), authors with ORCID/affiliation,
funders, licence, reference list, subject, ISSN, dates, citation count.
FILTER keeps works with abstracts; add 'type:journal-article' or query.bibliographic / subject terms to focus on finance
(e.g. filter container ISSNs of the top economics/finance journals, or `query.bibliographic=financial markets`).
Crossref also publishes an annual 'public data file' (all ~190M records as tar of JSON, via torrent / Metadata Plus) - the right route
for the whole corpus; this API fetcher is for subsets and incremental updates.

fetch(out_dir, limit=None)
  limit=N  -> sample: N works (rows=N, max 1000)
  limit=None -> every month window from now back to 1900 plus pre-1900, cursor-paged inside each window, plain JSONL of 1000 works each;
              resumable per window (done-<window>.marker; cursors expire after ~5 min so a half-done window is redone)
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.crossref.org/works"
FILTER = "has-abstract:true"
SELECT = (
    "DOI,title,container-title,abstract,author,issued,type,publisher,subject,ISSN,funder,license,"
    "is-referenced-by-count,references-count,URL"
)


def _windows():
    """Newest first: one window per month from this month back to 1900-01, then everything before 1900.
    Cursors expire after ~5 minutes of inactivity, so resumability is per window (a finished window leaves a
    done-<window>.marker; an interrupted one is simply redone)."""
    import datetime as dt

    today = dt.date.today()
    y, m = today.year, today.month
    while y >= 1900:
        nm = (y + (m == 12), m % 12 + 1)
        last = (dt.date(nm[0], nm[1], 1) - dt.timedelta(days=1)).day
        yield "%04d-%02d" % (y, m), "%04d-%02d-01" % (y, m), "%04d-%02d-%02d" % (y, m, last)
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    yield "pre1900", None, "1899-12-31"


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
        cursor = "*"
        page = 0
        wn = 0
        complete = False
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
    return {
        "files": files[:20],
        "records": n,
        "notes": "%d works written (window-partitioned by publication month); FILTER=%s" % (n, FILTER),
    }
