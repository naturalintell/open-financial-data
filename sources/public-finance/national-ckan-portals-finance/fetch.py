"""Fetch national-ckan-portals-finance: finance-related dataset metadata from five national CKAN open-data portals.

Portals: data.gov.ie (Ireland), data.gov.hk (Hong Kong), data.overheid.nl (Netherlands), data.gov.il (Israel),
dati.gov.it (Italy). One record = one catalogue entry (title, description, publisher, tags, licence, resource
formats and URLs) for a dataset matching one of the portal's finance search terms (English, Dutch or Italian). This is a catalogue crawl: the records are
metadata that tell a later session which underlying datasets to fetch.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records in total, spread over the first search terms
  limit=None -> every hit (up to the CKAN 10,000-row paging window) for every search term, de-duplicated by id
"""

import json
from pathlib import Path

from ofd.kit import ckan

EN = [
    "bank",
    "banking",
    "finance",
    "financial",
    "budget",
    "tax",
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
    "grants",
    "subsidy",
    "procurement",
    "company register",
    "exchange rate",
    "interest rate",
    "inflation",
    "gdp",
    "economic",
]
NL = [
    "bank",
    "financien",
    "begroting",
    "belasting",
    "verzekering",
    "effecten",
    "beleggen",
    "lening",
    "krediet",
    "hypotheek",
    "schuld",
    "pensioen",
    "fonds",
    "uitgaven",
    "inkomsten",
    "subsidie",
    "aanbesteding",
    "jaarrekening",
    "kamer van koophandel",
    "wisselkoers",
    "rente",
    "inflatie",
    "economie",
]
IT = [
    "banca",
    "finanza",
    "bilancio",
    "tasse",
    "assicurazione",
    "titoli",
    "investimento",
    "prestito",
    "credito",
    "mutuo",
    "debito",
    "pensione",
    "fondo",
    "spesa",
    "entrate",
    "contributi",
    "appalti",
    "camera di commercio",
    "tasso di cambio",
    "tasso di interesse",
    "inflazione",
    "pil",
    "economia",
]
PORTALS = [
    ("ie", "https://data.gov.ie", EN),
    ("hk", "https://data.gov.hk/en-data", EN),
    ("nl", "https://data.overheid.nl/data", NL),
    ("il", "https://data.gov.il", EN),
    ("it", "https://dati.gov.it/opendata", IT),
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "datasets.jsonl"
    seen, n = set(), 0
    counts = {}
    per_term = ckan.per_term_budget(limit, 20, 3)
    with open(out, "w", encoding="utf-8") as fh:
        for code, base, terms in PORTALS:
            api = ckan.search_url(base)
            for term in terms:
                for count, items in ckan.search_pages(api, term, per_term, sort=None):
                    counts["%s:%s" % (code, term)] = count
                    for p in items:
                        key = (code, p["id"])
                        if key in seen:
                            continue
                        seen.add(key)
                        fh.write(json.dumps(dict(ckan.slim(p, base), portal=code, matched_term=term), ensure_ascii=False) + "\n")
                        n += 1
                if limit is not None and per_term is not None and term == terms[1]:
                    break  # sample: two terms per portal
    return {"files": [str(out)], "records": n, "notes": "unique datasets %d; hit counts: %s" % (n, json.dumps(counts))}
