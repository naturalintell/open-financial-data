"""Fetch uk-parliament-committee-evidence: UK select committee oral evidence transcripts and written evidence submissions.

Official keyless Committees API (https://committees-api.parliament.uk/index.html).
  /api/OralEvidence?take=100&skip=N&StartDate=..&EndDate=..   metadata (witnesses, organisations, committee, inquiry), newest first
  /api/OralEvidence/<id>/Document/Html            JSON {"data": <base64 html transcript>}
  /api/WrittenEvidence?take=100&skip=N  and  /api/WrittenEvidence/<id>/Document/Html   (written submissions)

Output: oral/meta-<skip>.jsonl, oral/<id>.html, written/meta-<skip>.jsonl, written/<id>.html
fetch(out_dir, limit=None)
  limit=N    -> the N newest oral evidence sessions and N newest written submissions (metadata plus html)
  limit=None -> everything (about 16.6k oral sessions and 131k written submissions), walked month by month (windows are halved
                when over 1,500 items because deep Skip values time out), resumable (existing meta and html skipped)
"""

import base64
import datetime as dt
import json
from pathlib import Path

from ofd import http

BASE = "https://committees-api.parliament.uk/api/"
TAKE = 100
FIRST_YEAR = 2010  # the API holds nothing published earlier
MAX_WINDOW = 1500  # deep Skip values get very slow and then fail with HTTP 500 (observed past ~12,000), so windows stay small


def _page(api, start, end, skip, take):
    return http.get_json(BASE + api, params={"take": take, "skip": skip, "StartDate": start.isoformat(), "EndDate": end.isoformat()})


def _windows(api, start, end):
    """Date windows (newest first) of at most MAX_WINDOW items; a window is split in halves until it is small enough."""
    total = _page(api, start, end, 0, 1).get("totalResults", 0)
    if total == 0:
        return
    if total <= MAX_WINDOW or start >= end:
        yield start, end, total
        return
    mid = start + (end - start) // 2
    for w in _windows(api, mid + dt.timedelta(days=1), end):
        yield w
    for w in _windows(api, start, mid):
        yield w


def _kind(kind, out_dir, limit):
    d = out_dir / kind
    d.mkdir(parents=True, exist_ok=True)
    api = "OralEvidence" if kind == "oral" else "WrittenEvidence"
    n, files = 0, []
    today = dt.date.today()
    months = []
    y, m = today.year, today.month
    while (y, m) >= (FIRST_YEAR, 1):
        last = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
        months.append((dt.date(y, m, 1), min(last, today)))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    for mstart, mend in months:
        if limit is not None and n >= limit:
            break
        for wstart, wend, total in _windows(api, mstart, mend):
            skip = 0
            while skip < total and (limit is None or n < limit):
                take = TAKE if limit is None else min(TAKE, limit - n)
                meta = d / ("meta-%s-%s-%05d.jsonl" % (wstart, wend, skip))
                if meta.exists() and limit is None:
                    items = [json.loads(line) for line in meta.read_text(encoding="utf-8").splitlines() if line]
                else:
                    items = _page(api, wstart, wend, skip, take).get("items") or []
                    if not items:
                        break
                    meta.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
                files.append(str(meta))
                for it in items:
                    dest = d / ("%s.html" % it["id"])
                    n += 1
                    if dest.exists():
                        continue
                    try:
                        doc = http.get_json("%s%s/%s/Document/Html" % (BASE, api, it["id"]))
                        dest.write_bytes(base64.b64decode(doc["data"]))
                        files.append(str(dest))
                    except (http.FetchError, KeyError):
                        pass  # no html rendition for some items
                skip += len(items)
    return n, files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    total, files = 0, []
    for kind in ("oral", "written"):
        n, f = _kind(kind, out_dir, limit)
        total += n
        files += f
    return {"files": files[:20], "records": total, "notes": "oral transcripts plus written submissions (html)"}
