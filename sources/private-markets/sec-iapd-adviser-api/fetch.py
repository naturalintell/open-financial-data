"""Fetch sec-iapd-adviser-api: per-firm JSON from the SEC's Investment Adviser Public Disclosure (IAPD) site.

Two documented-by-use endpoints that the public adviserinfo.sec.gov web app itself calls (also used by the
open-source IAPD clients listed in prior_art):
  search:  https://api.adviserinfo.sec.gov/search/firm?query=<text>&nrows=<n>&start=<offset>&wt=json
  detail:  https://api.adviserinfo.sec.gov/search/firm/<CRD>        (Form ADV summary, registrations, regulators,
                                                                    disciplinary flags, Form CRS / brochure links)
Firm CRD numbers come from the search hits (_source.firm_source_id). Brochure PDFs and Form CRS PDFs are linked
from the detail JSON and are fetched by the sibling source sec-form-adv-brochures.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: top N search hits for a private-fund keyword, detail JSON for each
  limit=None -> search for every keyword in KEYWORDS (paged 100 at a time), then detail JSON for every distinct CRD
                (resumable: existing detail files are skipped). For complete coverage seed CRDs from the
                'Organization CRD#' column of the sec-form-adv bulk files instead.

Needs OFD_CONTACT in .env (the sec.gov family requires a contact email in the User-Agent).
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://api.adviserinfo.sec.gov/search/firm"
KEYWORDS = [
    "private equity",
    "hedge fund",
    "venture capital",
    "private credit",
    "capital partners",
    "asset management",
    "investment advisors",
    "fund management",
    "wealth",
    "advisory",
]
PAGE = 100


def _hits(query, start, rows):
    r = http.get_json(BASE, params={"query": query, "nrows": rows, "start": start, "wt": "json"})
    hits = ((r.get("hits") or {}).get("hits")) or []
    total = ((r.get("hits") or {}).get("total")) or 0
    return hits, total


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "firms").mkdir(parents=True, exist_ok=True)
    crds = []
    seen = set()
    queries = KEYWORDS[:1] if limit is not None else KEYWORDS
    for q in queries:
        start = 0
        while True:
            rows = PAGE if limit is None else min(PAGE, limit - len(crds))
            hits, total = _hits(q, start, rows)
            for h in hits:
                src = h.get("_source") or {}
                crd = str(src.get("firm_source_id") or "")
                if crd and crd not in seen:
                    seen.add(crd)
                    crds.append(crd)
            start += len(hits)
            if not hits or start >= total or start >= 10000 or (limit is not None and len(crds) >= limit):
                break
    files = []
    for crd in crds:
        dest = out_dir / "firms" / (crd + ".json")
        if not dest.exists():
            dest.write_text(json.dumps(http.get_json("%s/%s" % (BASE, crd)), ensure_ascii=False), encoding="utf-8")
        files.append(str(dest))
    return {"files": files[:60], "records": len(files), "notes": "%d distinct firm CRDs" % len(files)}
