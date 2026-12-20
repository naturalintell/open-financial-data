"""Fetch nsf-awards: every NSF award (1959-present) from the keyless NSF Award Search API.

The per-fiscal-year zip downloads on nsf.gov/awardsearch/download-awards currently list "No export
files available", so this uses the public Awards API (https://resources.research.gov/common/webapi/awardapisearch-v1.htm):
25 awards per request, filtered by award-date window, one JSON-lines file per month.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest months first, stop after about N awards
  limit=None -> every month back to 1959 (resumable: existing month files are skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://api.nsf.gov/services/v1/awards.json"
RPP = 25
FIRST_YEAR = 1959


def _month_windows_newest_first():
    today = dt.date.today()
    y, m = today.year, today.month
    while y >= FIRST_YEAR:
        start = dt.date(y, m, 1)
        end = dt.date(y + (m == 12), (m % 12) + 1, 1) - dt.timedelta(days=1)
        yield start, end
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def _fetch_window(start, end, cap=None):
    out, offset = [], 1
    while True:
        data = http.get_json(
            API, params={"rpp": RPP, "offset": offset, "dateStart": start.strftime("%m/%d/%Y"), "dateEnd": end.strftime("%m/%d/%Y")}
        )
        resp = data.get("response", {})
        if "serviceNotification" in resp:
            raise http.FetchError("NSF API: %s" % json.dumps(resp["serviceNotification"])[:300])
        batch = resp.get("award") or []
        out.extend(batch)
        total = int((resp.get("metadata") or {}).get("totalCount") or 0)
        offset += RPP
        if not batch or offset > total or (cap is not None and len(out) >= cap):
            return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for start, end in _month_windows_newest_first():
        if limit is not None and n >= limit:
            break
        dest = out_dir / ("awards_%s.jsonl" % start.strftime("%Y-%m"))
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        rows = _fetch_window(start, end, cap=None if limit is None else limit - n)
        if not rows:
            continue
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        n += len(rows)
    return {"files": files[:20], "records": n, "notes": "%d month file(s)" % len(files)}
