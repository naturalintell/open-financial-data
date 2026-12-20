"""Fetch github-financial-dataset-repos: GitHub repositories that publish or index financial text corpora and datasets.

One record per repository returned by the GitHub repository search API (keyless): full_name, description, stars, licence,
topics, pushed_at. Covers FinGPT, FinBERT, BBT-FinCorpus, awesome-lists, EDGAR crawlers and dataset repos.

fetch(out_dir, limit=None)
  limit=N    -> N repos per query for the first 2 queries
  limit=None -> every query in QUERIES, up to 3 pages of 100 each, de-duplicated by full_name
Unauthenticated search is limited to 10 requests/minute, so the fetcher sleeps between calls.
"""

import json
import time
from pathlib import Path

from ofd import http

API = "https://api.github.com/search/repositories"
QUERIES = [
    "financial nlp dataset",
    "financial corpus",
    "financial news dataset",
    "earnings call transcripts dataset",
    "sec filings dataset",
    "edgar corpus",
    "financial llm pretraining",
    "awesome financial nlp",
    "finance instruction dataset",
    "chinese financial corpus",
    "financial sentiment dataset",
    "financial question answering dataset",
    "10-k text dataset",
    "fomc text dataset",
    "stock tweets dataset",
    "financial named entity recognition",
]
KEEP = (
    "full_name",
    "html_url",
    "description",
    "stargazers_count",
    "forks_count",
    "language",
    "license",
    "topics",
    "created_at",
    "pushed_at",
    "archived",
    "size",
)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seen = {}
    queries = QUERIES if limit is None else QUERIES[:2]
    pages = 3 if limit is None else 1
    per_page = 100 if limit is None else min(100, limit)
    calls = 0
    for q in queries:
        for page in range(1, pages + 1):
            if calls:
                time.sleep(7)  # 10 unauthenticated search requests per minute
            calls += 1
            try:
                r = http.get_json(
                    API,
                    params={"q": q, "sort": "stars", "order": "desc", "per_page": per_page, "page": page},
                    headers={"Accept": "application/vnd.github+json"},
                )
            except Exception:
                if page == 1:
                    raise
                break
            items = r.get("items") or []
            for it in items:
                row = {k: it.get(k) for k in KEEP}
                row["license"] = (it.get("license") or {}).get("spdx_id")
                row["query"] = q
                seen.setdefault(it["full_name"], row)
            if len(items) < per_page:
                break
    dest = out_dir / "repos.jsonl"
    rows = sorted(seen.values(), key=lambda d: -(d["stargazers_count"] or 0))
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {
        "files": [str(dest)],
        "records": len(rows),
        "notes": "%d unique repos from %d queries (%d API calls)" % (len(rows), len(queries), calls),
    }
