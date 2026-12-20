"""Fetch kaggle-financial-datasets: catalogue of Kaggle datasets about financial text, news, filings and markets.

Uses the Kaggle public API (GET https://www.kaggle.com/api/v1/datasets/list). Listing and searching public datasets works
without any credentials (20 results per page, verified live); if KAGGLE_USERNAME and KAGGLE_KEY happen to be set in .env they
are sent as HTTP Basic auth, but they are optional and no account is needed. Downloading dataset files is NOT done here.
One record per dataset: ref (owner/slug), title, size in bytes, licence, vote and download counts, last update, tags.

fetch(out_dir, limit=None)
  limit=N    -> the first N datasets of page 1 for the first 3 searches
  limit=None -> every search term, pages until empty or 20 pages (400 results per search)
"""

import base64
import json
import time
from pathlib import Path

from ofd import config, http

API = "https://www.kaggle.com/api/v1/datasets/list"
SEARCHES = [
    "financial news",
    "financial sentiment",
    "sec filings",
    "10-k",
    "earnings call",
    "stock market news",
    "finance text",
    "financial statements",
    "fomc",
    "central bank",
    "annual reports",
    "stock tweets",
    "crypto news",
    "financial qa",
    "loan",
    "credit",
    "bankruptcy",
    "mergers acquisitions",
    "banking complaints",
    "company fundamentals",
]
KEEP = (
    "ref",
    "title",
    "subtitle",
    "totalBytes",
    "licenseName",
    "voteCount",
    "downloadCount",
    "viewCount",
    "lastUpdated",
    "usabilityRating",
    "tags",
    "ownerName",
    "creatorName",
    "url",
    "kernelCount",
)


def _page(q, page, auth):
    """One listing page. Kaggle answers bursts with a bare HTTP 404, so back off and retry; None = end of results."""
    for wait in (10, 30, 60, None):
        try:
            return http.get_json(API, params={"search": q, "sortBy": "votes", "page": page}, headers=auth or None)
        except http.FetchError as e:
            if e.status != 404:
                raise
            if wait is None:
                if page == 1:
                    raise
                return None
            time.sleep(wait)


def fetch(out_dir, limit=None):
    user, key = config.get("KAGGLE_USERNAME"), config.get("KAGGLE_KEY")
    auth = {}
    if user and key:  # optional: the listing endpoint also answers anonymous requests
        auth = {"Authorization": "Basic " + base64.b64encode(("%s:%s" % (user, key)).encode()).decode()}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seen = {}
    searches = SEARCHES if limit is None else SEARCHES[:3]
    for q in searches:
        page = 1
        while page <= (20 if limit is None else 1):
            time.sleep(2)  # about 1 request per 2 s keeps Kaggle from throttling (bursts get HTTP 404)
            rows = _page(q, page, auth)
            if not rows:
                break
            if limit is not None:
                rows = rows[:limit]
            for r in rows:
                rec = {k: r.get(k) for k in KEEP}
                rec["tags"] = [
                    t.get("fullPath") or t.get("fullPathNullable") or t.get("name") for t in (r.get("tags") or []) if isinstance(t, dict)
                ]
                rec["query"] = q
                seen.setdefault(r.get("ref"), rec)
            page += 1
    dest = out_dir / "datasets.jsonl"
    rows = sorted(seen.values(), key=lambda d: -(d.get("voteCount") or 0))
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"files": [str(dest)], "records": len(rows), "notes": "%d unique datasets from %d searches" % (len(rows), len(searches))}
