"""Fetch treasurydirect-auctions: every US Treasury security ever auctioned or announced (TreasuryDirect web service).

GET https://www.treasurydirect.gov/TA_WS/securities/search?format=json&pagesize=N&pagenum=K
returns one JSON object per security (CUSIP, type, auction/issue/maturity dates, rates, yields,
bid-to-cover, awarded amounts by bidder class, TIPS fields, announcement/results PDF names).
Newest first. Paging stops at the first empty page.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N most recent securities (one page of N)
  limit=None -> every security since 1979, 1000 per page, written as securities_pNNN.jsonl
Also saves the upcoming-auctions feed (securities/upcoming) as upcoming.json.
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://www.treasurydirect.gov/TA_WS/securities"
PAGE = 1000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, pagenum = [], 0, 1
    size = PAGE if limit is None else min(PAGE, limit)
    while True:
        rows = http.get_json(BASE + "/search", params={"format": "json", "pagesize": size, "pagenum": pagenum})
        if not rows:
            break
        dest = out_dir / ("securities_p%03d.jsonl" % pagenum)
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        n += len(rows)
        if limit is not None or len(rows) < size:
            break
        pagenum += 1
    try:
        up = http.get_json(BASE + "/upcoming", params={"format": "json"})
        (out_dir / "upcoming.json").write_text(json.dumps(up, ensure_ascii=False), encoding="utf-8")
        files.append(str(out_dir / "upcoming.json"))
    except http.FetchError:
        pass
    return {"files": files, "records": n, "notes": "%d securities in %d page(s)" % (n, len(files))}
