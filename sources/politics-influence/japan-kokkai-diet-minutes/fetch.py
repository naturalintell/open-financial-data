"""Fetch japan-kokkai-diet-minutes: National Diet Library Kokkai (Diet proceedings) search API.

API docs: https://kokkai.ndl.go.jp/api.html  (keyless, JSON, Japanese)
  GET https://kokkai.ndl.go.jp/api/meeting?from=YYYY-MM-DD&until=YYYY-MM-DD&maximumRecords=10&startRecord=N&recordPacking=json
returns full meeting records including every speech (speaker, party, text). The API caps full-text meeting
records at 10 per request and needs at least one search condition (a date range qualifies).

fetch(out_dir, limit=None)
  limit=N    -> newest N meetings (one request of N<=10 records, or a few pages)
  limit=None -> every meeting 1947-present, month by month (about 109k meetings), one JSONL file per year, resumable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://kokkai.ndl.go.jp/api/meeting"
PAGE = 10


def _page(frm, until, start):
    return http.get_json(API, params={"from": frm, "until": until, "maximumRecords": PAGE, "startRecord": start, "recordPacking": "json"})


def _month_ranges(newest_first):
    today = dt.date.today()
    months = [(y, m) for y in range(1947, today.year + 1) for m in range(1, 13) if (y, m) <= (today.year, today.month)]
    if newest_first:
        months.reverse()
    for y, m in months:
        first = dt.date(y, m, 1)
        last = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
        yield y, m, first.isoformat(), last.isoformat()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n, files = 0, []
    if limit is not None:
        out = out_dir / "meetings_sample.jsonl"
        files.append(str(out))
        with open(out, "w", encoding="utf-8") as fh:
            for y, m, frm, until in _month_ranges(True):
                start = 1
                while True:
                    data = _page(frm, until, start)
                    recs = data.get("meetingRecord") or []
                    for r in recs:
                        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                        n += 1
                        if n >= limit:
                            return {"files": files, "records": n, "notes": "newest meetings, sample"}
                    nxt = data.get("nextRecordPosition")
                    if not recs or not nxt:
                        break
                    start = nxt
        return {"files": files, "records": n, "notes": "sample"}
    for y, m, frm, until in _month_ranges(False):
        out = out_dir / ("meetings_%04d-%02d.jsonl" % (y, m))
        if out.exists():
            files.append(str(out))
            continue
        tmp = out.with_suffix(".part")
        cnt = 0
        with open(tmp, "w", encoding="utf-8") as fh:
            start = 1
            while True:
                data = _page(frm, until, start)
                recs = data.get("meetingRecord") or []
                for r in recs:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                    cnt += 1
                nxt = data.get("nextRecordPosition")
                if not recs or not nxt:
                    break
                start = nxt
        tmp.rename(out)
        files.append(str(out))
        n += cnt
    return {"files": files, "records": n, "notes": "all Diet meetings by month"}
