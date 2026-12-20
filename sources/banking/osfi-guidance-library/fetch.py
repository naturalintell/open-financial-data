"""Fetch osfi-guidance-library: OSFI (Canada) guidance library: guidelines, rules, advisories and instructions for
banks, insurers and pension plans.

osfi-bsif.gc.ca/en/guidance/guidance-library is a paged list (?page=0..N, 50 items) of documents such as Capital Adequacy
Requirements (CAR) chapters, Liquidity Adequacy Requirements, Corporate Governance, Integrity and Security, B-10 third-party
risk, regulatory reporting manuals, and archived versions. Each item is an HTML page at
/en/guidance/guidance-library/<slug> with the full text (and often a PDF twin, which this fetcher does not duplicate).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N documents in listing order
  limit=None -> every document on every listing page (resumable)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.osfi-bsif.gc.ca"
LIST = BASE + "/en/guidance/guidance-library"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    files, n, page, seen = [], 0, 0, set()
    while True:
        html = http.get_text(LIST, params={"page": page})
        slugs = []
        for s in re.findall(r'href="/en/guidance/guidance-library/([^"#?/]+)"', html):
            if s not in slugs and s not in seen:
                slugs.append(s)
        if not slugs:
            break
        for s in slugs:
            seen.add(s)
            dest = out_dir / "docs" / (s + ".html")
            if not dest.exists():
                try:
                    http.download("%s/%s" % (LIST, s), dest, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample: %d documents" % n}
        page += 1
    return {"files": files, "records": n, "notes": "%d documents over %d listing pages" % (n, page)}
