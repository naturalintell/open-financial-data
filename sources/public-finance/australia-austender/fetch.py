"""Fetch australia-austender: Australian Government contract notices (AusTender) as OCDS.

Keyless OCDS API run by the Department of Finance:
  GET https://api.tenders.gov.au/ocds/findByDates/contractPublished/{start}T00:00:00Z/{end}T00:00:00Z
      -> OCDS release package, 100 releases per page, follow links.next (cursor)
Other finders exist (contractStart, contractEnd, contractLastModified, findById, findByAgency); published-date
windows give each contract notice once. Releases hold the agency, the supplier with ABN, value, UNSPSC
category, procurement method, dates and description.

  limit=N    -> sample mode: the N newest releases
  limit=None -> weekly windows from START to today, one JSONL file per window in contracts/ (resumable)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://api.tenders.gov.au/ocds/findByDates/contractPublished/%sT00:00:00Z/%sT00:00:00Z"
START = dt.date(2007, 7, 1)


def _window(a, b, cap=None):
    url, out = API % (a.isoformat(), b.isoformat()), []
    while url:
        d = http.get_json(url, retries=3)
        out.extend(d.get("releases") or [])
        if cap is not None and len(out) >= cap:
            return out[:cap]
        url = (d.get("links") or {}).get("next")
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir) / "contracts"
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    end = dt.date.today() + dt.timedelta(days=1)
    step = dt.timedelta(days=7)
    while end > START and (limit is None or n < limit):
        start = max(START, end - step)
        dest = out_dir / ("%s_%s.jsonl" % (start.isoformat(), end.isoformat()))
        if limit is not None or not dest.exists():
            rel = _window(start, end, cap=None if limit is None else limit - n)
            dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rel), encoding="utf-8")
            n += len(rel)
        files.append(str(dest))
        end = start
    return {"files": files, "records": n, "notes": "%d window files, %d releases fetched this run" % (len(files), n)}
