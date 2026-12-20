"""Fetch data-europa-eu-catalogue-finance: finance-related dataset metadata from data.europa.eu.

One record = one dataset entry in the European Data Portal (which harvests ~2M datasets from 35+ national
and EU portals): multilingual title and description (kept as the English text when present, else the
first language), publisher, keywords, country, distributions with format and URL.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records spread over the first search terms
  limit=None -> every hit (up to the 10,000-row paging window) for every term, de-duplicated by id
"""

import json
from pathlib import Path

from ofd import http

API = "https://data.europa.eu/api/hub/search/search"
TERMS = [
    "bank",
    "banking",
    "finance",
    "financial",
    "budget",
    "tax",
    "taxation",
    "insurance",
    "securities",
    "stock exchange",
    "investment",
    "loan",
    "credit",
    "mortgage",
    "debt",
    "bond",
    "pension",
    "fund",
    "expenditure",
    "revenue",
    "public spending",
    "grants",
    "subsidy",
    "state aid",
    "company register",
    "exchange rate",
    "interest rate",
    "inflation",
    "gdp",
    "procurement",
    "annual accounts",
]
PAGE = 100
WINDOW = 10000


def _pick(v):
    if isinstance(v, dict):
        return v.get("en") or next(iter(v.values()), None)
    return v


def _slim(r):
    dist = []
    for d in (r.get("distributions") or [])[:25]:
        dist.append(
            {
                "title": _pick(d.get("title")),
                "format": (d.get("format") or {}).get("label") if isinstance(d.get("format"), dict) else d.get("format"),
                "url": (d.get("access_url") or [None])[0] if isinstance(d.get("access_url"), list) else d.get("access_url"),
                "license": (d.get("license") or {}).get("resource") if isinstance(d.get("license"), dict) else None,
            }
        )
    kws = []
    for k in (r.get("keywords") or [])[:40]:
        kws.append(k.get("label") if isinstance(k, dict) else k)
    pub = r.get("publisher") or {}
    return {
        "id": r.get("id"),
        "title": _pick(r.get("title")),
        "description": (_pick(r.get("description")) or "")[:4000],
        "languages": sorted((r.get("title") or {}).keys())[:30] if isinstance(r.get("title"), dict) else None,
        "keywords": kws,
        "publisher": _pick(pub.get("name")) if isinstance(pub, dict) else pub,
        "country": (r.get("country") or {}).get("id") if isinstance(r.get("country"), dict) else r.get("country"),
        "catalog": (r.get("catalog") or {}).get("id") if isinstance(r.get("catalog"), dict) else r.get("catalog"),
        "modified": r.get("modified"),
        "landing_page": r.get("landing_page"),
        "distributions": dist,
        "url": "https://data.europa.eu/data/datasets/%s" % r.get("id"),
    }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "datasets.jsonl"
    seen, n = set(), 0
    counts = {}
    per_term = None if limit is None else max(5, limit // 4)
    with open(out, "w", encoding="utf-8") as fh:
        for term in TERMS:
            page, got = 0, 0
            while True:
                size = PAGE if per_term is None else min(PAGE, per_term - got)
                q = '"%s"' % term if " " in term else term  # phrase match: unquoted multi-word terms OR-match every word
                res = http.get_json(API, params={"q": q, "limit": size, "page": page, "filter": "dataset"})["result"]
                counts[term] = res.get("count")
                items = res.get("results") or []
                for r in items:
                    got += 1
                    if r.get("id") in seen:
                        continue
                    seen.add(r.get("id"))
                    fh.write(json.dumps(dict(_slim(r), matched_term=term), ensure_ascii=False) + "\n")
                    n += 1
                page += 1
                if not items or page * size >= min(res.get("count", 0), WINDOW) or (per_term is not None and got >= per_term):
                    break
            if limit is not None and n >= limit:
                break
    return {"files": [str(out)], "records": n, "notes": "unique datasets %d; per-term hit counts: %s" % (n, json.dumps(counts))}
