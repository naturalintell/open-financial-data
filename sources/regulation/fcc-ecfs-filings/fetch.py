"""Fetch fcc-ecfs-filings: FCC Electronic Comment Filing System (ECFS) filings via the public API.

GET https://publicapi.fcc.gov/ecfs/filings?api_key=KEY&limit=N&offset=M&sort=date_received,DESC&date_received=[gte]YYYY-MM-DD&date_received=[lt]YYYY-MM-DD
Each filing has submission type, filers, law firms, proceedings (docket names such as 17-108), dates, an
express_comment flag and, for express comments, the comment text in text_data. Longer filings are PDF/Word documents
whose src URLs point at www.fcc.gov/ecfs/document/<id>/<n>; those URLs returned Akamai 403 to a non-browser client when
tested, so documents are recorded as links only (see difficulty notes).

Needs a free api.data.gov key in FCC_API_KEY. Written from the live response shape seen with DEMO_KEY (a handful of calls
succeeded before the key was rate limited): needs_setup.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent filings
  limit=None -> every filing, walked by month windows of date_received, 100 per page (resumable per month file)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

API = "https://publicapi.fcc.gov/ecfs/filings"
START = dt.date(1996, 1, 1)
PAGE = 100


def _month_ends(today):
    d = dt.date(today.year, today.month, 1)
    while d >= START:
        nxt = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        yield d, nxt
        d = dt.date(d.year - (d.month == 1), (d.month - 2) % 12 + 1, 1)


def fetch(out_dir, limit=None):
    key = config.require("FCC_API_KEY", "Free key: https://www.fcc.gov/ecfs/help/public_api (see manual_setup.steps).")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        data = http.get_json(API, params={"api_key": key, "limit": limit, "sort": "date_received,DESC"})
        rows = data.get("filing") or []
        dest = out_dir / "sample.jsonl"
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        return {"files": [str(dest)], "records": len(rows), "notes": "most recent filings"}
    for lo, hi in _month_ends(dt.date.today()):
        dest = out_dir / ("%04d-%02d.jsonl" % (lo.year, lo.month))
        if dest.exists():
            continue
        offset, rows = 0, []
        while True:
            data = http.get_json(
                API,
                params={
                    "api_key": key,
                    "limit": PAGE,
                    "offset": offset,
                    "sort": "date_received,ASC",
                    "date_received": ["[gte]%s" % lo, "[lt]%s" % hi],
                },
            )
            got = data.get("filing") or []
            rows += got
            if len(got) < PAGE:
                break
            offset += PAGE
        tmp = dest.with_suffix(".part")
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        tmp.rename(dest)
        files.append(str(dest))
        n += len(rows)
    return {"files": files[:30], "records": n, "notes": "month files"}
