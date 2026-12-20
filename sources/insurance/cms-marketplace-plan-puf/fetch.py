"""Fetch cms-marketplace-plan-puf: CMS Health Insurance Exchange (Marketplace) Public Use Files, plan years 2014-present.

Per plan year CMS posts zips of CSV/XML data on download.cms.gov/marketplace-puf/<year>/:
  plan-attributes-puf   every QHP: issuer, plan id, metal level, deductibles, MOOP, network, formulary URL
  rate-puf              base premiums by plan, age, tobacco, rating area (the big one)
  benefits-and-cost-sharing-puf  per-plan benefit design and cost sharing by service
  service-area-puf, network-puf, business-rules-puf, plan-id-crosswalk-puf, quality-puf, machine-readable-url-puf ...
Links are scraped from the CMS public-use-files page, so new years and file types appear automatically.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest-effort files: newest plan year, plan-attributes then others, N zips
  limit=None -> every linked zip, resumable (existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.cms.gov/marketplace/resources/data/public-use-files"
LINK = re.compile(r'href="(https://download\.cms\.gov/marketplace-puf/(\d{4})/([a-z0-9-]+)\.zip)"')


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    found = sorted({m for m in LINK.findall(html)}, key=lambda t: (-int(t[1]), t[2]))
    if not found:
        raise RuntimeError("no marketplace-puf zips linked on %s; layout may have changed" % PAGE)
    if limit is not None:
        found = found[:limit]
    files, nbytes = [], 0
    for url, year, name in found:
        dest = out_dir / year / (name + ".zip")
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d zips, %d bytes; records counts files" % (len(files), nbytes)}
