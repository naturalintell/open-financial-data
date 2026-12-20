"""Fetch unpaywall-open-access-locations: Unpaywall open-access status and full-text locations for DOIs.

Unpaywall (OurResearch) tells, for each Crossref DOI, whether a free version exists and where (publisher page, repository,
PDF URL, licence, version). Free API, but every request must carry a contact email as ?email= (your own, set in
the UNPAYWALL_EMAIL environment variable; never hard-coded here). For the full 250M-DOI table use the annual snapshot or
the data feed (also email-gated, see manual_setup).

  GET https://api.unpaywall.org/v2/search?query=<terms>&is_oa=true&page=<N>&email=<UNPAYWALL_EMAIL>   (50 hits per page)
  GET https://api.unpaywall.org/v2/<DOI>?email=<UNPAYWALL_EMAIL>

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N search hits for "stock market"
  limit=None -> hits for each finance and economics query term (up to the API's page limit of 100 pages per query),
                resumable at query level
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://api.unpaywall.org/v2/search"
QUERIES = [
    "stock market",
    "monetary policy",
    "asset pricing",
    "corporate finance",
    "banking regulation",
    "financial crisis",
    "inflation",
    "central bank",
    "credit risk",
    "financial stability",
]


def fetch(out_dir, limit=None):
    email = config.require(
        "UNPAYWALL_EMAIL",
        "Unpaywall requires a contact email on every request: add UNPAYWALL_EMAIL=<your email> to .env (see manual_setup in source.json).",
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    queries = QUERIES[:1] if limit is not None else QUERIES
    files, total = [], 0
    for q in queries:
        dest = out_dir / ("search_" + q.replace(" ", "_") + ".jsonl")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        n = 0
        with open(dest, "w", encoding="utf-8") as fh:
            for page in range(1, 101):
                r = http.get_json(API, params={"query": q, "is_oa": "true", "page": page, "email": email})
                results = r.get("results", [])
                if not results:
                    break
                for hit in results:
                    fh.write(json.dumps(hit.get("response", hit), ensure_ascii=False) + "\n")
                    n += 1
                if limit is not None and n >= limit:
                    break
        files.append(str(dest))
        total += n
        if limit is not None:
            break
    return {"files": files, "records": total, "notes": "%d Unpaywall search hits" % total}
