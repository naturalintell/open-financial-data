"""Fetch za-pmg-committee-meetings: South African Parliament committee meeting minutes and reports (PMG open API).

Parliamentary Monitoring Group public API (no key), CC BY 3.0 ZA content:
  GET https://api.pmg.org.za/committee-meeting/?per_page=50&page=N
Each result is one committee meeting with 'committee' (name, house), 'date', 'title', 'summary' and 'body' (the meeting minutes /
report as HTML), plus attendance_url. ~35,400 meetings, 2000-present, 50 per page (~710 pages). Other endpoints on the same API:
bill, committee, hansard (plenary), question_reply, member, tabled-committee-report, call-for-comment.

Output: pages/page-NNNN.jsonl (one meeting per line, body kept as HTML).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N meetings (first page(s))
  limit=None -> every page, resumable (existing page files are skipped except page 1, newest first, which is refreshed)
"""

import json
import time
from pathlib import Path

from ofd import http

URL = "https://api.pmg.org.za/committee-meeting/"
PER_PAGE = 50


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    files, n, page = [], 0, 1
    while True:
        dest = out_dir / "pages" / ("page-%04d.jsonl" % page)
        if dest.exists() and page > 1 and limit is None:
            files.append(str(dest))
            page += 1
            continue
        if page > 1:
            time.sleep(0.8)  # PMG asks for polite use; about 1 request per second
        d = http.get_json(URL, params={"per_page": PER_PAGE, "page": page}, timeout=120)
        rows = d.get("results") or []
        if not rows:
            break
        if limit is not None:
            rows = rows[: limit - n]
        with open(dest, "w", encoding="utf-8") as fh:
            for r in rows:
                c = r.get("committee") or {}
                rec = {
                    "id": r.get("id"),
                    "date": r.get("date"),
                    "title": r.get("title"),
                    "committee_id": r.get("committee_id"),
                    "committee": c.get("name"),
                    "house": (c.get("house") or {}).get("name"),
                    "summary": r.get("summary"),
                    "body": r.get("body"),
                    "url": r.get("url"),
                }
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        files.append(str(dest))
        n += len(rows)
        if (limit is not None and n >= limit) or not d.get("next"):
            break
        page += 1
    return {"files": files[:20], "records": n, "notes": "%d committee meetings, %d page files" % (n, len(files))}
