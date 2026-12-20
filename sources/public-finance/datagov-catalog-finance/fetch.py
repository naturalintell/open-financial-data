"""Fetch datagov-catalog-finance: finance-related dataset metadata from the Data.gov catalogue.

One record = one Data.gov catalogue entry (DCAT: title, description, publisher, keywords, distributions)
matching a finance search term. The catalogue holds ~527k US federal, state, city and county datasets;
this fetcher enumerates the finance-matching slice so the datasets worth pulling can be chosen from it.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records spread over the first search terms
  limit=None -> every hit (cursor-paged, up to MAX_PAGES x 1000 per term) for every term, de-duplicated
"""

import json
from pathlib import Path

from ofd import http

API = "https://catalog.data.gov/search"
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
    "spending",
    "grants",
    "subsidy",
    "contracts awards",
    "checkbook",
    "payroll",
    "exchange rate",
    "interest rate",
    "inflation",
    "gdp",
    "economic",
    "procurement",
    "audit",
    "annual financial report",
    "capital improvement",
]
MAX_PAGES = 20  # per term; 1000 rows per page


def _slim(r):
    dcat = r.get("dcat") or {}
    dist = []
    for d in (dcat.get("distribution") or [])[:25]:
        dist.append(
            {"title": d.get("title"), "format": d.get("format") or d.get("mediaType"), "url": d.get("downloadURL") or d.get("accessURL")}
        )
    pub = dcat.get("publisher") or {}
    return {
        "slug": r.get("slug"),
        "identifier": r.get("identifier"),
        "title": r.get("title"),
        "description": (r.get("description") or "")[:4000],
        "keyword": (r.get("keyword") or [])[:40],
        "theme": r.get("theme"),
        "publisher": r.get("publisher") or pub.get("name"),
        "organization": (r.get("organization") or {}).get("name") if isinstance(r.get("organization"), dict) else r.get("organization"),
        "access_level": r.get("access_level"),
        "has_download": r.get("has_download"),
        "modified": dcat.get("modified"),
        "landing_page": dcat.get("landingPage"),
        "license": dcat.get("license"),
        "distribution": dist,
        "url": "https://catalog.data.gov/dataset/%s" % r.get("slug"),
    }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "datasets.jsonl"
    seen, n = set(), 0
    per_term = None if limit is None else max(5, limit // 4)
    with open(out, "w", encoding="utf-8") as fh:
        for term in TERMS:
            after, got, pages = None, 0, 0
            while True:
                size = 1000 if per_term is None else min(1000, per_term - got)
                params = {"q": term, "per_page": size}
                if after:
                    params["after"] = after
                page = http.get_json(API, params=params)
                items = page.get("results") or []
                for r in items:
                    got += 1
                    key = r.get("identifier") or r.get("slug")
                    if key in seen:
                        continue
                    seen.add(key)
                    fh.write(json.dumps(dict(_slim(r), matched_term=term), ensure_ascii=False) + "\n")
                    n += 1
                after = page.get("after")
                pages += 1
                if not items or not after or pages >= MAX_PAGES or (per_term is not None and got >= per_term):
                    break
            if limit is not None and n >= limit:
                break
    return {"files": [str(out)], "records": n, "notes": "unique datasets %d across %d terms" % (n, len(TERMS))}
