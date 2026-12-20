"""Fetch reddit-finance-arctic-shift: posts and comments from finance subreddits via the Arctic Shift archive.

Arctic Shift (github.com/ArthurHeitmann/arctic_shift) republishes the Reddit archive as monthly .zst dumps (Academic Torrents,
all of Reddit) and a free API at https://arctic-shift.photon-reddit.com (no key). This fetcher pages the API per subreddit,
oldest first, for the finance subreddits in SUBREDDITS, writing JSON lines per subreddit and kind:
  <subreddit>/posts.jsonl, <subreddit>/comments.jsonl   (fields below only, to keep rows small)
Resumable: the last created_utc written is read back from the file and paging continues from it.

fetch(out_dir, limit=None)
  limit=N  -> sample: N posts (first 3 subreddits, ~N/3 each) and N comments from r/wallstreetbets only
  limit=None -> every post and comment of every subreddit in SUBREDDITS (~7.7M posts, ~183M comments; use the
              official monthly dumps for that volume - the API is 'limited, no guarantees' and rate-limits with 429)
"""

import json
import time
from pathlib import Path

from ofd import http

API = "https://arctic-shift.photon-reddit.com/api/%s/search"
SUBREDDITS = [
    "wallstreetbets",
    "investing",
    "stocks",
    "SecurityAnalysis",
    "personalfinance",
    "options",
    "StockMarket",
    "economics",
    "algotrading",
    "Bogleheads",
    "CryptoCurrency",
    "FinancialCareers",
    "ValueInvesting",
    "financialindependence",
    "Daytrading",
    "thetagang",
    "quant",
    "Finance",
    "dividends",
]
FIELDS = {
    "posts": "id,subreddit,author,created_utc,title,selftext,score,num_comments,url,link_flair_text",
    "comments": "id,subreddit,author,created_utc,body,score,link_id,parent_id",
}


def _last_ts(path):
    last = None
    if path.exists():
        with open(path, "rb") as fh:
            for line in fh:
                try:
                    last = json.loads(line)["created_utc"]
                except (ValueError, KeyError):
                    pass
    return last


def _pull(sub, kind, dest, want):
    dest.parent.mkdir(parents=True, exist_ok=True)
    after = _last_ts(dest)
    n = 0
    with open(dest, "a", encoding="utf-8") as fh:
        while want is None or n < want:
            params = {"subreddit": sub, "limit": 100, "sort": "asc", "fields": FIELDS[kind]}
            params["after"] = (after + 1) if after else "2005-01-01"
            for attempt in range(8):
                try:
                    r = http.get_json(API % kind, params=params, timeout=120)
                except http.FetchError as e:
                    # the API answers its own timeouts as HTTP 422 "Timeout. Maybe slow down a bit"
                    if e.status in (429, 422) and ("Timeout" in str(e) or e.status == 429):
                        time.sleep(15 * (attempt + 1))
                        continue
                    raise
                if r.get("error") and "Timeout" in str(r["error"]):
                    time.sleep(10 * (attempt + 1))
                    continue
                break
            rows = r.get("data") or []
            if not rows:
                if r.get("error"):
                    raise http.FetchError("arctic shift: %s" % r["error"])
                break
            for row in rows[: (want - n) if want is not None else None]:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
            after = rows[-1]["created_utc"]
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    files = []
    if limit is not None:
        plan = [(s, "posts", max(1, limit // 3)) for s in SUBREDDITS[:3]] + [("wallstreetbets", "comments", limit)]
    else:
        plan = [(s, k, None) for s in SUBREDDITS for k in ("posts", "comments")]
    for sub, kind, want in plan:
        dest = out_dir / sub / (kind + ".jsonl")
        total += _pull(sub, kind, dest, want)
        files.append(str(dest))
    return {"files": files[:20], "records": total, "notes": "%d rows written via the Arctic Shift API" % total}
