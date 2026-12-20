"""Fetch federalreservehistory-org: Federal Reserve History (Board of Governors), essays, events, people and timelines.

The site (https://www.federalreservehistory.org/) lists about 440 pages in /sitemap.xml: scholarly essays on crises and
policy (Great Depression, Banking Panics, Volcker disinflation, 2007-09 crisis), dated events, biographies and timelines.

fetch(out_dir, limit=None)
  limit=N    -> the first N essay pages (the richest text), saved as HTML
  limit=None -> every sitemap URL (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.federalreservehistory.org/sitemap.xml"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = re.findall(r"<loc>([^<]+)</loc>", http.get_text(SITEMAP))
    if limit is not None:
        urls = [u for u in urls if "/essays/" in u][:limit]
    files = []
    for u in urls:
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", u.split("federalreservehistory.org/", 1)[1] or "home") + ".html"
        dest = out_dir / name
        if not dest.exists():
            try:
                dest.write_bytes(http.get(u).content)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d pages of %d sitemap URLs" % (len(files), len(urls))}
