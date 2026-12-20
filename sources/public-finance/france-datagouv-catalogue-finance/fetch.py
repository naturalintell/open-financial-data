"""Fetch france-datagouv-catalogue-finance: finance-related dataset metadata from data.gouv.fr.

One record = one dataset in the French national open-data platform (about 75k datasets from ministries,
agencies, regions and communes, including DGFiP, Banque de France, INSEE, Cour des comptes, communes'
budgets) matching a French or English finance search term: title, description, organisation, tags,
licence, update frequency, and every resource with format, size and URL.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records spread over the first search terms
  limit=None -> every hit for every term (page_size 100, all pages), de-duplicated by dataset id
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.data.gouv.fr/api/1/datasets/"
TERMS = [
    "banque",
    "bancaire",
    "finance",
    "financier",
    "finances publiques",
    "budget",
    "budget communal",
    "impot",
    "fiscalite",
    "taxe",
    "assurance",
    "valeurs mobilieres",
    "bourse",
    "investissement",
    "pret",
    "credit",
    "hypotheque",
    "dette",
    "obligation",
    "retraite",
    "fonds",
    "depenses",
    "recettes",
    "subvention",
    "aides",
    "marches publics",
    "comptes",
    "bilan",
    "entreprises",
    "taux de change",
    "taux d'interet",
    "inflation",
    "pib",
    "economie",
    "bank",
    "financial",
    "tax",
    "insurance",
    "budget execution",
]
PAGE = 100


def _slim(d):
    org = d.get("organization") or {}
    res = []
    for r in (d.get("resources") or [])[:40]:
        res.append(
            {
                "title": r.get("title"),
                "format": r.get("format"),
                "url": r.get("url"),
                "filesize": r.get("filesize"),
                "mime": r.get("mime"),
                "last_modified": r.get("last_modified"),
            }
        )
    return {
        "id": d.get("id"),
        "slug": d.get("slug"),
        "title": d.get("title"),
        "description": (d.get("description") or "")[:4000],
        "organization": org.get("name"),
        "tags": (d.get("tags") or [])[:40],
        "license": d.get("license"),
        "frequency": d.get("frequency"),
        "created_at": d.get("created_at"),
        "last_modified": d.get("last_modified"),
        "temporal_coverage": d.get("temporal_coverage"),
        "spatial": (d.get("spatial") or {}).get("granularity") if isinstance(d.get("spatial"), dict) else None,
        "metrics": d.get("metrics"),
        "resources": res,
        "url": d.get("page"),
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
                res = http.get_json(API, params={"q": term, "page_size": size, "page": page})
                counts[term] = res.get("total")
                items = res.get("data") or []
                for d in items:
                    got += 1
                    if d.get("id") in seen:
                        continue
                    seen.add(d.get("id"))
                    fh.write(json.dumps(dict(_slim(d), matched_term=term), ensure_ascii=False) + "\n")
                    n += 1
                page += 1
                if not items or not res.get("next_page") or (per_term is not None and got >= per_term):
                    break
            if limit is not None and n >= limit:
                break
    return {"files": [str(out)], "records": n, "notes": "unique datasets %d; per-term hit counts: %s" % (n, json.dumps(counts))}
