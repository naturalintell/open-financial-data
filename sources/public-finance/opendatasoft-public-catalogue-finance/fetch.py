"""Fetch opendatasoft-public-catalogue-finance: finance-related datasets in the Opendatasoft public data network.

One record = one dataset in the Opendatasoft aggregated catalogue (data.opendatasoft.com federates hundreds of
city, regional, national and corporate portals, many French and Belgian) matching a finance search term: title,
description (HTML stripped), themes, keywords, publisher, licence, row count, field names, and the
Explore v2.1 records and exports endpoints on the owning portal.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records spread over the first search terms
  limit=None -> every hit (up to the 10,000-row offset window) for every term, de-duplicated by dataset_uid
"""

import json
import re
from pathlib import Path

from ofd import http

API = "https://data.opendatasoft.com/api/explore/v2.1/catalog/datasets"
TERMS = [
    "bank",
    "banque",
    "banking",
    "finance",
    "financial",
    "financier",
    "budget",
    "tax",
    "impot",
    "fiscal",
    "insurance",
    "assurance",
    "securities",
    "investment",
    "investissement",
    "loan",
    "pret",
    "credit",
    "mortgage",
    "debt",
    "dette",
    "bond",
    "pension",
    "retraite",
    "fund",
    "expenditure",
    "depenses",
    "revenue",
    "recettes",
    "spending",
    "subvention",
    "grants",
    "marches publics",
    "procurement",
    "comptes",
    "bilan",
    "company register",
    "entreprises",
    "exchange rate",
    "inflation",
    "economic",
]
PAGE = 100
WINDOW = 10000
_TAG = re.compile(r"<[^>]+>")


def _text(v):
    return re.sub(r"\s+", " ", _TAG.sub(" ", v or "")).strip()


def _slim(r):
    m = (r.get("metas") or {}).get("default") or {}
    dc = (r.get("metas") or {}).get("dcat") or {}
    return {
        "dataset_id": r.get("dataset_id"),
        "dataset_uid": r.get("dataset_uid"),
        "title": m.get("title"),
        "description": _text(m.get("description"))[:3000],
        "theme": m.get("theme"),
        "keyword": (m.get("keyword") or [])[:30],
        "language": m.get("language"),
        "publisher": m.get("publisher"),
        "license": m.get("license"),
        "records_count": m.get("records_count"),
        "modified": m.get("modified"),
        "data_processed": m.get("data_processed"),
        "references": m.get("references"),
        "created": dc.get("created"),
        "fields": [f.get("name") for f in (r.get("fields") or [])][:80],
        "has_records": r.get("has_records"),
        "url": "https://data.opendatasoft.com/explore/dataset/%s/" % r.get("dataset_id"),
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
                res = http.get_json(API, params={"where": 'search("%s")' % term, "limit": size, "offset": offset})
                total = res.get("total_count", 0)
                counts[term] = total
                items = res.get("results") or []
                for r in items:
                    got += 1
                    row = _slim(r)
                    key = row["dataset_uid"] or row["dataset_id"]
                    if key in seen:
                        continue
                    seen.add(key)
                    fh.write(json.dumps(dict(row, matched_term=term), ensure_ascii=False) + "\n")
                    n += 1
                offset += len(items)
                if not items or offset >= min(total, WINDOW) or offset + PAGE > WINDOW or (per_term is not None and got >= per_term):
                    break
            if limit is not None and n >= limit:
                break
    return {"files": [str(out)], "records": n, "notes": "unique datasets %d; per-term hit counts: %s" % (n, json.dumps(counts))}
