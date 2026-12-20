"""Fetch nyt-archive-api: New York Times Archive API, article metadata (headline, abstract, snippet, lead paragraph, keywords,
section, URL) for every month 1851-present. No full text.

https://api.nytimes.com/svc/archive/v1/{year}/{month}.json?api-key=<key>   one call = one month (~5k-20k docs)
Free key from the NYT Developer Portal; limits 500 requests/day and 5/minute (12 s between calls is safe).
Also: Article Search API (/svc/search/v2/articlesearch.json, same key) and Most Popular; Times Newswire.
Terms (developer.nytimes.com/terms): non-commercial use of the API, no caching beyond what the app needs, no bulk
redistribution; treat as research-only and keep out of any redistributed corpus.

fetch(out_dir, limit=None)
  limit=N    -> N months (default 1: 2020-01), saved as raw JSON.
  limit=None -> every month from 1851-09 to now, 12 s apart, resumable (existing files skipped); ~2,000 calls = 4 days
                at the 500/day cap.
"""

import datetime as dt
import json
import time
from pathlib import Path

from ofd import config, http

URL = "https://api.nytimes.com/svc/archive/v1/%d/%d.json"


def fetch(out_dir, limit=None):
    key = config.require("NYT_API_KEY", "Free key: https://developer.nytimes.com/get-started (see manual_setup.steps)")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    months = [(y, m) for y in range(1851, today.year + 1) for m in range(1, 13) if (1851, 9) <= (y, m) <= (today.year, today.month)]
    if limit is not None:
        months = [(2020, 1)] * 1 if limit <= 1 else [(2020, 1), (2008, 10)][:limit]
    files, n = [], 0
    for y, m in months:
        dest = out_dir / ("%04d-%02d.json" % (y, m))
        if dest.exists():
            continue
        d = http.get_json(URL % (y, m), params={"api-key": key}, timeout=180)
        dest.write_text(json.dumps(d))
        n += len(d.get("response", {}).get("docs", []))
        files.append(str(dest))
        time.sleep(12)
    return {"files": files[:50], "records": n, "notes": "%d month files" % len(files)}
