"""Fetch hf-financial-nlp-datasets: a catalogue of the existing open financial NLP datasets on the Hugging Face Hub.

Purpose: let the corpus be compared with what already exists (FinPile-like mixes, FinGPT, FinQA, TAT-QA, FinanceBench, FiQA,
Financial PhraseBank, SEC/10-K corpora, earnings-call transcripts, FOMC, financial news, stock tweets, crypto ...). One record
per dataset repo: id, author, downloads, likes, tags (incl. license:<x>, language, task categories), createdAt, lastModified,
description (card summary), gated/private flags. Public API, no token: https://huggingface.co/api/datasets?search=<q>.

fetch(out_dir, limit=None)
  limit=N  -> sample: first page (<= N repos) of the 3 queries financial, finance, sec
  limit=None -> every query in QUERIES, all result pages (Link rel=next), de-duplicated by id into catalog.jsonl
"""

import json
import re
from pathlib import Path

from ofd import http

API = "https://huggingface.co/api/datasets"
QUERIES = [
    "financial",
    "finance",
    "sec filings",
    "10-k",
    "earnings call",
    "stock",
    "fomc",
    "central bank",
    "economics",
    "banking",
    "fintech",
    "financial news",
    "crypto",
    "investing",
    "fiqa",
    "finqa",
    "tax",
    "accounting",
    "xbrl",
    "annual report",
    "credit",
    "insurance",
    "mortgage",
    "trading",
    "market",
    "bloomberg",
    "reuters",
    "wallstreetbets",
    "quant",
    "esg",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seen = {}
    queries = QUERIES if limit is None else QUERIES[:3]
    for q in queries:
        url, params = (
            API,
            {"search": q, "limit": 100 if limit is None else min(100, limit), "sort": "downloads", "direction": -1, "full": "true"},
        )
        pages = 0
        while url:
            r = http.get(url, params=params)
            for d in r.json():
                seen.setdefault(
                    d["id"],
                    {
                        k: d.get(k)
                        for k in (
                            "id",
                            "author",
                            "downloads",
                            "likes",
                            "tags",
                            "createdAt",
                            "lastModified",
                            "description",
                            "gated",
                            "private",
                        )
                    }
                    | {"query": q},
                )
            pages += 1
            m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("link", ""))
            url, params = (m.group(1), None) if (m and limit is None and pages < 20) else (None, None)
    dest = out_dir / "catalog.jsonl"
    rows = sorted(seen.values(), key=lambda d: -(d["downloads"] or 0))
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"files": [str(dest)], "records": len(rows), "notes": "%d unique dataset repos from %d queries" % (len(rows), len(queries))}
