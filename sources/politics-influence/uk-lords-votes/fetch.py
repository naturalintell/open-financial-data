"""Fetch uk-lords-votes: House of Lords divisions with every peer's recorded vote.

Official keyless Lords Votes API (https://lordsvotes-api.parliament.uk/index.html).
  search: /data/Divisions/search?take=N&skip=M
  total:  /data/Divisions/searchTotalResults
  detail: /data/Divisions/<divisionId>   (full contents / notContents member lists, tellers, notes)

Output: divisions/<divisionId>.json
fetch(out_dir, limit=None)
  limit=N    -> N newest divisions with detail
  limit=None -> all divisions (about 3,300), resumable (existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://lordsvotes-api.parliament.uk/data/Divisions/"
PAGE = 100


def fetch(out_dir, limit=None):
    out = Path(out_dir) / "divisions"
    out.mkdir(parents=True, exist_ok=True)
    files, n, skip = [], 0, 0
    while limit is None or n < limit:
        take = PAGE if limit is None else min(PAGE, limit - n)
        rows = http.get_json(BASE + "search", params={"take": take, "skip": skip})
        if not rows:
            break
        for r in rows:
            dest = out / ("%d.json" % r["divisionId"])
            if not dest.exists():
                dest.write_text(json.dumps(http.get_json(BASE + str(r["divisionId"])), ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            n += 1
        skip += len(rows)
        if len(rows) < take:
            break
    return {"files": files[:20], "records": n, "notes": "%d Lords divisions with per-peer votes" % n}
