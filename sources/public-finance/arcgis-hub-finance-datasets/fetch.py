"""Fetch arcgis-hub-finance-datasets: finance-related datasets across ArcGIS Hub open-data sites.

One record = one ArcGIS Hub dataset (feature layer or table published by a city, county, state, agency or
company on ArcGIS Online) matching a finance search term: name, description, owner, tags, licence, row
count (recordCount), field names and the FeatureServer URL, which serves the rows through
`<url>/query?where=1%3D1&outFields=*&f=json`.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records spread over the first search terms
  limit=None -> up to MAX_PAGES x 100 hits for every term, de-duplicated by dataset id
"""

import json
from pathlib import Path

from ofd import http

API = "https://hub.arcgis.com/api/v3/datasets"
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
    "property assessment",
    "economic development",
    "capital improvement",
]
PAGE = 100
MAX_PAGES = 100  # 10,000 hits per term


def _slim(a):
    return {
        "id": a.get("id"),
        "name": a.get("name"),
        "type": a.get("type"),
        "description": (a.get("searchDescription") or a.get("description") or "")[:3000],
        "snippet": a.get("snippet"),
        "owner": a.get("owner"),
        "org_name": a.get("orgName"),
        "tags": (a.get("tags") or [])[:30],
        "categories": a.get("categories"),
        "license": a.get("license"),
        "record_count": a.get("recordCount"),
        "field_names": (a.get("fieldNames") or [])[:80],
        "modified": a.get("modified"),
        "created": a.get("created"),
        "url": a.get("url"),
        "slug": a.get("slug"),
        "downloadable": a.get("downloadable"),
        "open_data": a.get("openData"),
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
            page, got = 1, 0
            while True:
                size = PAGE if per_term is None else min(PAGE, per_term - got)
                res = http.get_json(API, params={"q": term, "page[size]": size, "page[number]": page})
                total = (res.get("meta") or {}).get("total")
                counts[term] = total
                items = res.get("data") or []
                for d in items:
                    got += 1
                    row = _slim(d.get("attributes") or {})
                    if row["id"] in seen:
                        continue
                    seen.add(row["id"])
                    fh.write(json.dumps(dict(row, matched_term=term), ensure_ascii=False) + "\n")
                    n += 1
                page += 1
                if (
                    not items
                    or (total is not None and (page - 1) * size >= total)
                    or page > MAX_PAGES
                    or (per_term is not None and got >= per_term)
                ):
                    break
            if limit is not None and n >= limit:
                break
    return {"files": [str(out)], "records": n, "notes": "unique datasets %d; per-term hit counts: %s" % (n, json.dumps(counts))}
