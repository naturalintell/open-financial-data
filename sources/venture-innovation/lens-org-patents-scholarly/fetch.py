"""Fetch lens-org-patents-scholarly: The Lens (Cambia / Queensland Univ. of Technology) patent and scholarly API.

The Lens links ~150M+ patent documents (INPADOC and national offices incl. CNIPA, JPO, KIPO, EPO, WIPO) to ~270M scholarly
works through patent-citation-of-literature links. Access to the API needs a token from a Lens account (scholarly API trial
or subscription); bulk data by agreement. This fetcher uses the documented POST https://api.lens.org/patent/search and has
not been run for lack of a token.
  LENS_API_TOKEN   API token from https://www.lens.org/lens/user/subscriptions
fetch(out_dir, limit=None)
  limit=N    -> sample: N patents matching the query (bibliographic, abstract, claims, citations)
  limit=None -> every English-language patent, year by year (year_published 1900..now), scroll paging 1,000 per request,
                one patents-<year>.jsonl per year (finished years are skipped on rerun)
"""

import datetime
import json
from pathlib import Path

from ofd import config, http

URL = "https://api.lens.org/patent/search"
INCLUDE = ["lens_id", "jurisdiction", "doc_number", "kind", "date_published", "biblio", "abstract", "claims"]


def _query(year):
    return {"bool": {"must": [{"term": {"lang": "en"}}, {"term": {"year_published": year}}]}}


def _year(out_dir, year, hdr, limit):
    """Scroll through one publication year (scroll ids last about a minute, so resume is per year, not per page)."""
    out = out_dir / ("patents-%d.jsonl" % year)
    if out.exists() and limit is None:
        return out, sum(1 for _ in open(out, encoding="utf-8")), 0
    tmp = out.with_name(out.name + ".part")
    n, scroll, total = 0, None, 0
    with open(tmp, "w", encoding="utf-8") as fh:
        while True:
            size = min(1000, (limit - n) if limit is not None else 1000)
            body = (
                {"scroll_id": scroll, "scroll": "1m", "include": INCLUDE}
                if scroll
                else {"query": _query(year), "size": size, "scroll": "1m", "include": INCLUDE}
            )
            d = http.request(URL, method="POST", json_body=body, headers=hdr, timeout=120).json()
            total = d.get("total", total)
            rows = d.get("data", [])
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += len(rows)
            scroll = d.get("scroll_id")
            if not rows or not scroll or (limit is not None and n >= limit):
                break
    tmp.rename(out)
    return out, n, total


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    token = config.require("LENS_API_TOKEN", "Request a token at https://www.lens.org (free trial for the scholarly API).")
    hdr = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    years = [datetime.date.today().year - 1] if limit is not None else range(datetime.date.today().year, 1899, -1)
    files, n = [], 0
    for y in years:
        out, k, total = _year(out_dir, y, hdr, limit)
        if k:
            files.append(str(out))
        n += k
    return {"files": files, "records": n, "notes": "Lens patent search scroll, one file per publication year"}
