"""Fetch metaculus-forecasts: Metaculus forecasting questions with community-prediction summaries.

Public anonymous endpoint https://www.metaculus.com/api/posts/?limit=100&offset=N (newest first; about 14,000 posts:
questions, conversions and notebooks across economics, finance, politics, geopolitics, AI). No key is needed for read access.

Output: posts/page-<offset>.jsonl, one post (question metadata, resolution, aggregate forecasts) per line.
fetch(out_dir, limit=None)
  limit=N    -> N pages of 100 posts
  limit=None -> all pages until empty, resumable (existing page files are skipped)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://www.metaculus.com/api/posts/"
PAGE = 100


def fetch(out_dir, limit=None):
    out = Path(out_dir) / "posts"
    out.mkdir(parents=True, exist_ok=True)
    files, n, off, pages = [], 0, 0, 0
    while limit is None or pages < limit:
        dest = out / ("page-%06d.jsonl" % off)
        if dest.exists():
            off += PAGE
            pages += 1
            continue
        d = http.get_json(URL, params={"limit": PAGE, "offset": off, "order_by": "-published_at"})
        rows = d.get("results") or []
        if not rows:
            break
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        n += len(rows)
        off += PAGE
        pages += 1
    return {"files": files, "records": n, "notes": "%d posts" % n}
