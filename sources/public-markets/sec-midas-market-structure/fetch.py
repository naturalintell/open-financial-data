"""Fetch sec-midas-market-structure: SEC MIDAS market structure data downloads.

The SEC publishes quarterly/periodic zip files of market quality metrics computed from the MIDAS system
(order, quote, trade and cancel messages from all national exchanges): per-security daily metrics, per
security and exchange, by exchange, decile/quartile summaries, quote-life hazard/survivor distributions
and conditional cancel/trade distributions. Landing pages (one per series) link to the zip files under
https://www.sec.gov/files/opa/data/market-structure/ .

Because the zip links are only on the landing pages, fetch.py reads each landing page, collects every
href ending in .zip (or .csv), and downloads them. Needs OFD_CONTACT in .env (sec.gov User-Agent rule).
NOT live-tested here (no OFD_CONTACT). Verified by reading the live pages through a third-party reader: the six page paths below exist and
the zips are linked as /files/opa/data/market-structure/<series>/<name>.zip, e.g. .../metrics-individual-security/individual_security_2026_q3.zip.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files found across the landing pages, each capped at 5 MB
  limit=None -> every linked file in full (resumable: existing files are skipped)
"""

import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

ROOT = "https://www.sec.gov"
PAGES = [
    "/data-research/sec-markets-data/marketstructuredata-security",
    "/data-research/sec-markets-data/market-structure-data-security-exchange",
    "/data-research/sec-markets-data/marketstructuredata-exchange",
    "/data-research/sec-markets-data/marketstructuredata-hazards-survivors",
    "/data-research/sec-markets-data/marketstructuredata-decile-quartile",
    "/data-research/sec-markets-data/marketstructuredata-conditional-cancel",
]  # the five series pages plus the individual-security page, as linked from /data-research/sec-markets-data


def _links():
    seen = []
    for p in PAGES:
        try:
            html = http.get_text(ROOT + p)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue  # a series page moved: skip it rather than lose the others
            raise
        for m in re.finditer(r'href="([^"]+\.(?:zip|csv))"', html, re.I):
            u = urljoin(ROOT + p, m.group(1))
            if u not in seen:
                seen.append(u)
    return seen


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = _links()
    if not links:
        raise http.FetchError("no zip/csv links found on the market structure landing pages (layout changed?)", None, ROOT)
    files = []
    for u in links[: limit if limit is not None else None]:
        dest = out_dir / u.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(u, dest, max_bytes=5_000_000 if limit is not None else None)
        files.append(str(dest))
    return {"files": files[:30], "records": len(files), "notes": "%d of %d linked files" % (len(files), len(links))}
