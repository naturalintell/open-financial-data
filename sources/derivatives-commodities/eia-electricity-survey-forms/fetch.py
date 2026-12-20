"""Fetch eia-electricity-survey-forms: EIA electricity survey microdata (Forms EIA-860, EIA-861, EIA-923 and predecessors).

EIA publishes one zip of Excel workbooks per survey year on three landing pages:
  https://www.eia.gov/electricity/data/eia860/   generator-level inventory of US power plants (owner, capacity, fuel, status, retirements)
  https://www.eia.gov/electricity/data/eia861/   utility annual sales, revenues, customers, demand response, net metering, by utility and state
  https://www.eia.gov/electricity/data/eia923/   monthly plant-level generation, fuel receipts and costs, fuel stocks (includes Form 906/920 history)
The fetcher scrapes each landing page for .zip links (current files and the archive/ directory) and downloads them.
Zips contain .xlsx/.xls; parsing is a later stage (no third-party parser in the harness).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest-year (oldest) zips of each form, which are well under 2 MB each
  limit=None -> every listed zip for the three forms (resumable by file; about 1.5 GB)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGES = {
    "eia860": "https://www.eia.gov/electricity/data/eia860/",
    "eia861": "https://www.eia.gov/electricity/data/eia861/",
    "eia923": "https://www.eia.gov/electricity/data/eia923/",
}
HREF = re.compile(r'href="([^"]+\.zip)"', re.I)


def _links(form, page):
    html = http.get_text(page, retries=3, timeout=90)
    seen, out = set(), []
    for h in HREF.findall(html):
        url = urllib.parse.quote(urllib.parse.urljoin(page, h.strip()), safe=":/%?&=")
        if url not in seen:
            seen.add(url)
            out.append(url)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for form, page in PAGES.items():
        urls = sorted(_links(form, page), key=lambda u: re.findall(r"(\d{4})", u.rsplit("/", 1)[-1])[:1] or ["9999"])
        if limit:
            urls = urls[:limit]
        for u in urls:
            dest = out_dir / form / u.rsplit("/", 1)[-1]
            if not (dest.exists() and dest.stat().st_size > 0):
                http.download(u, dest, retries=3)
            files.append(str(dest))
            nbytes += dest.stat().st_size
    return {"files": files[:40], "records": len(files), "notes": "%d zips, %d bytes" % (len(files), nbytes)}
