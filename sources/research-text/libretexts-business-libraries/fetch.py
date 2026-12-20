"""Fetch libretexts-business-libraries: LibreTexts Business Library pages for Finance and Accounting textbooks.

The site sitemap (https://biz.libretexts.org/sitemap.xml, about 37,000 URLs) is filtered to the Bookshelves/Finance,
Bookshelves/Accounting and Bookshelves/Business shelves (open textbooks and chapter pages, CC licensed). Each page
is saved as raw HTML. robots.txt declares Crawl-delay 5, which this fetcher honours with a 5 second pause.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N pages spread evenly across the shelves (every k-th URL)
  limit=None -> every page on the two shelves (about 3,100), resumable (existing files are skipped)
"""

import re
import time
import urllib.parse
from pathlib import Path

from ofd import http

HOST = "https://biz.libretexts.org"
SHELVES = ("Bookshelves/Finance/", "Bookshelves/Accounting/")
CRAWL_DELAY = 5.0


def urls():
    xml = http.get_text(HOST + "/sitemap.xml", max_bytes=20_000_000)
    out = []
    for loc in re.findall(r"<loc>([^<]+)</loc>", xml):
        path = loc[len(HOST) + 1 :] if loc.startswith(HOST + "/") else ""
        if path.startswith(SHELVES):
            out.append(loc)
    return sorted(out)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    allu = urls()
    if limit is not None and limit < len(allu):
        step = len(allu) / float(limit)
        chosen = [allu[int(i * step)] for i in range(limit)]
    else:
        chosen = allu
    files, total, err = [], 0, 0
    for u in chosen:
        name = urllib.parse.unquote(u[len(HOST) + 1 :]).replace("/", "__")[:180] + ".html"
        dest = out_dir / name
        if not dest.exists():
            time.sleep(CRAWL_DELAY)
            try:
                http.download(u, dest)
            except http.FetchError:
                err += 1
                continue
        files.append(str(dest))
        total += dest.stat().st_size
    return {
        "files": files[:60],
        "records": len(files),
        "notes": "%d URLs on the two shelves; %d pages saved (%.1f MB); %d errors" % (len(allu), len(files), total / 1e6, err),
    }
