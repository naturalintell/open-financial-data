"""Fetch uk-commons-votes: UK House of Commons divisions with every member's recorded vote.

Official keyless Commons Votes API (https://commonsvotes-api.parliament.uk/swagger/ui/index).
  search:  /data/divisions.json/search?queryParameters.take=N&queryParameters.skip=M&queryParameters.startDate=1900-01-01
  detail:  /data/division/<DivisionId>.json   (full Ayes / Noes / NoVoteRecorded member lists)

Output: <out_dir>/divisions/<DivisionId>.json  (one file per division, detail record)
fetch(out_dir, limit=None)
  limit=N    -> N newest divisions (search page 1 plus N detail calls)
  limit=None -> every division since 2016 (about 2,500), resumable: existing files are skipped
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://commonsvotes-api.parliament.uk/data/"
PAGE = 100


def _search(skip, take):
    return http.get_json(
        BASE + "divisions.json/search",
        params={"queryParameters.take": take, "queryParameters.skip": skip, "queryParameters.startDate": "1900-01-01"},
    )


def fetch(out_dir, limit=None):
    out = Path(out_dir) / "divisions"
    out.mkdir(parents=True, exist_ok=True)
    files, n, skip = [], 0, 0
    while limit is None or n < limit:
        take = PAGE if limit is None else min(PAGE, limit - n)
        rows = _search(skip, take)
        if not rows:
            break
        for r in rows:
            dest = out / ("%d.json" % r["DivisionId"])
            if not dest.exists():
                detail = http.get_json(BASE + "division/%d.json" % r["DivisionId"])
                dest.write_text(json.dumps(detail, ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            n += 1
        skip += len(rows)  # the API caps a page at 25 whatever `take` says, so only an empty page ends the run
    return {"files": files[:20], "records": n, "notes": "%d divisions with per-member votes" % n}
