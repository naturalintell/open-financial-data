"""Fetch socrata-discovery-finance-datasets: finance-related datasets across every public Socrata portal.

One record = one Socrata dataset (state, city, county, federal and international open-data portals running
Socrata) matching a finance search term: name, description, column names and types, owning domain,
tags, licence, page views and download counts, permalink. The record count per dataset is not in the
catalogue; the SODA endpoint https://<domain>/resource/<id>.json serves the rows themselves.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records spread over the first search terms
  limit=None -> every hit (up to the 10,000-row offset window) for every term, de-duplicated by (domain, id)
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.us.socrata.com/api/catalog/v1"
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
    "stock",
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
    "checkbook",
    "payroll",
    "grants",
    "subsidy",
    "contracts",
    "vendor payments",
    "procurement",
    "audit",
    "business licenses",
    "property assessment",
    "economic",
]
PAGE = 100
WINDOW = 10000


def _slim(r):
    res, cls, meta = r.get("resource") or {}, r.get("classification") or {}, r.get("metadata") or {}
    pv = res.get("page_views") or {}
    return {
        "id": res.get("id"),
        "domain": meta.get("domain"),
        "name": res.get("name"),
        "description": (res.get("description") or "")[:4000],
        "attribution": res.get("attribution"),
        "columns_name": res.get("columns_name"),
        "columns_datatype": res.get("columns_datatype"),
        "created_at": res.get("createdAt"),
        "updated_at": res.get("updatedAt"),
        "data_updated_at": res.get("data_updated_at"),
        "page_views_total": pv.get("page_views_total"),
        "download_count": res.get("download_count"),
        "category": cls.get("domain_category"),
        "tags": (cls.get("domain_tags") or [])[:30],
        "license": meta.get("license"),
        "permalink": r.get("permalink"),
        "link": r.get("link"),
        "soda_url": "https://%s/resource/%s.json" % (meta.get("domain"), res.get("id")),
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
            offset, got = 0, 0
            while True:
                size = PAGE if per_term is None else min(PAGE, per_term - got)
                res = http.get_json(API, params={"q": term, "only": "datasets", "limit": size, "offset": offset})
                counts[term] = res.get("resultSetSize")
                items = res.get("results") or []
                for r in items:
                    got += 1
                    row = _slim(r)
                    key = (row["domain"], row["id"])
                    if key in seen:
                        continue
                    seen.add(key)
                    fh.write(json.dumps(dict(row, matched_term=term), ensure_ascii=False) + "\n")
                    n += 1
                offset += len(items)
                if not items or offset >= min(res.get("resultSetSize", 0), WINDOW) or (per_term is not None and got >= per_term):
                    break
            if limit is not None and n >= limit:
                break
    return {"files": [str(out)], "records": n, "notes": "unique datasets %d; per-term hit counts: %s" % (n, json.dumps(counts))}
