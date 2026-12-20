"""Fetch uk-the-gazette-notices: The Gazette (London, Edinburgh, Belfast) notices data feed.

https://www.thegazette.co.uk/all-notices/notice/data.json is the keyless feed behind the site's search:
company and personal insolvency (winding-up, administration, dividends), partnerships, deceased estates,
company-law notices (strike-off, dissolution, capital reduction), planning and honours. Each entry carries
the notice id, code, publication time, category and the notice text as an HTML fragment.

robots.txt asks for Crawl-delay: 10, so this fetcher sleeps 10 s between requests. The feed returns at most
100 entries per page and only about 10,000 results per query, so the date range is split recursively until
a window holds fewer than 9,900 notices.

Output: notices/<start>_<end>.jsonl  (one JSON entry per line, as returned by the feed)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: pages of 100 from the most recent 3 days until N notices are saved
  limit=None -> the whole feed from 1998-01-01 (resumable: finished windows listed in done.txt)
"""

import datetime as dt
import json
import time
from pathlib import Path

from ofd import http

FEED = "https://www.thegazette.co.uk/all-notices/notice/data.json"
DELAY = 10.0  # robots.txt Crawl-delay
PAGE = 100
MAX_WINDOW = 9900


def _page(a, b, page):
    time.sleep(DELAY)
    return http.get_json(
        FEED,
        params={"results-page-size": PAGE, "results-page": page, "start-publish-date": a.isoformat(), "end-publish-date": b.isoformat()},
    )


def _window(a, b, out_dir, done, done_f, cap=None):
    """Save one window (splitting if too big). Returns number of notices saved."""
    key = "%s_%s" % (a, b)
    if key in done:
        return 0
    first = _page(a, b, 1)
    total = int(first.get("f:total") or 0)
    if total > MAX_WINDOW and a < b:
        mid = a + (b - a) // 2
        return _window(a, mid, out_dir, done, done_f, cap) + _window(mid + dt.timedelta(days=1), b, out_dir, done, done_f, cap)
    n, page, d = 0, 1, first
    dest = out_dir / "notices" / (key + ".jsonl")
    with open(dest, "w", encoding="utf-8") as fh:
        while True:
            for e in d.get("entry") or []:
                fh.write(json.dumps(e, ensure_ascii=False) + "\n")
                n += 1
                if cap is not None and n >= cap:
                    return n
            if page * PAGE >= total or not d.get("entry"):
                break
            page += 1
            d = _page(a, b, page)
    done_f.open("a").write(key + "\n")
    done.add(key)
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "notices").mkdir(parents=True, exist_ok=True)
    done_f = out_dir / "done.txt"
    done = set(done_f.read_text().split()) if done_f.exists() else set()
    today = dt.date.today()
    if limit is not None:
        n = _window(today - dt.timedelta(days=3), today, out_dir, set(), done_f, cap=limit)
    else:
        n = _window(dt.date(1998, 1, 1), today, out_dir, done, done_f)
    files = [str(p) for p in sorted((out_dir / "notices").glob("*.jsonl"))]
    return {"files": files[:20], "records": n, "notes": "%d notices (10 s crawl delay between requests)" % n}
