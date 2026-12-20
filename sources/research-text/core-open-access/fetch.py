"""Fetch core-open-access: CORE (core.ac.uk), the world's largest aggregator of open-access research papers and full texts.

CORE aggregates ~10,000 repositories and journals: 300M+ metadata records and tens of millions of full texts (incl. many
economics/finance working papers from university and central-bank repositories).
Two routes, both free but gated:
  * API v3 (this fetcher): https://api.core.ac.uk/v3/search/works with a free API key (Bearer token), scroll paging, 100 per call,
    each work has title, abstract, fullText, authors, DOI, year, publisher, language, downloadUrl, dataProviders.
  * Dataset dump (749 GB compressed, 2.7 TB extracted, 2024-07-12): credentials mailed after a request form at
    https://core.ac.uk/services/dataset . Use that for the whole corpus.
Needs CORE_API_KEY (config.require raises NeedsSetup if missing).

fetch(out_dir, limit=None)
  limit=N  -> sample: N works of the QUERY below (one page, max 100)
  limit=None -> scroll through ALL matches of QUERY (resumable via scroll.txt), 100 works per file
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://api.core.ac.uk/v3/search/works"
# Narrow the crawl to finance/economics; set QUERY = "_exists_:fullText" to take every full text.
QUERY = '(fieldsOfStudy:"economics" OR fieldsOfStudy:"finance" OR fieldsOfStudy:"business") AND _exists_:fullText'


def fetch(out_dir, limit=None):
    key = config.require(
        "CORE_API_KEY", "Free key: https://core.ac.uk/services/api (register, then 'Get API key'; put CORE_API_KEY=... in .env)"
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    state = out_dir / "scroll.txt"
    scroll = state.read_text().strip() if state.exists() else None
    hdr = {"Authorization": "Bearer " + key}
    n = 0
    page = len(list(out_dir.glob("works-*.json")))
    files = []
    while True:
        body = {"q": QUERY, "limit": 100 if limit is None else min(100, limit), "scroll": True}
        if scroll:
            body["scrollId"] = scroll
        r = http.request(API, json_body=body, headers=hdr, method="POST", timeout=180).json()
        res = r.get("results") or []
        if not res:
            break
        dest = out_dir / ("works-%06d.json" % page)
        dest.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
        page += 1
        n += len(res)
        scroll = r.get("scrollId")
        if scroll:
            state.write_text(scroll)
        if limit is not None and n >= limit:
            break
    return {"files": files[:20], "records": n, "notes": "%d works" % n}
