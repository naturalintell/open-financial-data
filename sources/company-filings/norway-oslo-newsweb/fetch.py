"""Fetch norway-oslo-newsweb: Oslo Bors NewsWeb, Norway's officially appointed mechanism (OAM) for issuer news.

NewsWeb (https://newsweb.oslobors.no) is a single-page app on top of a JSON API at api3.oslo.oslobors.no
that is not documented but is public and keyless:
  GET /v1/newsreader/list?fromDate=YYYY-MM-DD&toDate=YYYY-MM-DD    -> up to 600 message headers (overflow flag)
  GET /v1/newsreader/message?messageId=N                           -> body text and attachment list

Output: news/YYYY-MM-DD.jsonl, one JSON line per message (header merged with body and attachments).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest messages (walking back day by day from today)
  limit=None -> every day from 1998-01-01 (resumable: finished days are skipped; days where the API reports
                overflow (>600 messages) are listed in overflow_days.txt for a messageId-range follow-up)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://api3.oslo.oslobors.no/v1/newsreader/"


def _day(day, out_dir, cap=None):
    d = http.get_json(API + "list", params={"fromDate": day.isoformat(), "toDate": day.isoformat()})
    heads = (d.get("data") or {}).get("messages") or []
    rows = []
    for h in heads[:cap]:
        m = http.get_json(API + "message", params={"messageId": h["messageId"]})
        body = (m.get("data") or {}).get("message") or {}
        rows.append(
            {**h, "body": body.get("body"), "attachments": body.get("attachments"), "overflow": (d.get("data") or {}).get("overflow")}
        )
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "news").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    day = dt.date.today()
    first = dt.date(1998, 1, 1)
    while day >= first:
        dest = out_dir / "news" / (day.isoformat() + ".jsonl")
        if limit is None and dest.exists() and day != dt.date.today():
            day -= dt.timedelta(days=1)
            continue
        rows = _day(day, out_dir, None if limit is None else limit - n)
        if rows and rows[0].get("overflow"):  # the list API returns at most 600 headers per query: never lose that silently
            with open(out_dir / "overflow_days.txt", "a") as fh:
                fh.write(day.isoformat() + "\n")
        if rows:
            dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            files.append(str(dest))
            n += len(rows)
        if limit is not None and n >= limit:
            break
        day -= dt.timedelta(days=1)
    return {"files": files[:20], "records": n, "notes": "%d messages in %d day files" % (n, len(files))}
