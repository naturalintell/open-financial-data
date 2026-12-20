"""Fetch congressional-hearings: congressional committee hearing transcripts (govinfo collection CHRG).

Discovery: govinfo's keyless sitemaps (https://www.govinfo.gov/sitemap/CHRG_sitemap_index.xml -> one sitemap per
year -> /app/details/CHRG-<congress><chamber>hrg<number> package ids). For each package the full printed transcript
is https://www.govinfo.gov/content/pkg/<pkg>/html/<pkg>.htm (text in a <pre> block) - witness statements, Q&A and
exhibits. Hearings from the 1930s onward, about 46,700 packages in the sitemaps, of which about 35,900 have an html transcript.

Output: <out_dir>/<year>/<pkg>.htm

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest hearings (newest year sitemap first)
  limit=None -> every hearing, newest first (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/CHRG_sitemap_index.xml"
HTML = "https://www.govinfo.gov/content/pkg/%s/html/%s.htm"


def _packages_newest_first():
    sitemaps = re.findall(r"<loc>(.*?)</loc>", http.get_text(INDEX))
    for sm in sorted(sitemaps, reverse=True):
        year = re.search(r"CHRG_(\d{4})_", sm).group(1)
        entries = re.findall(r"/details/(CHRG-[^<]+)</loc>\s*<lastmod>([^<]*)", http.get_text(sm))
        for pkg, _mod in sorted(set(entries), key=lambda e: e[1], reverse=True):
            yield year, pkg


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, size = [], 0, 0
    for year, pkg in _packages_newest_first():
        if limit is not None and n >= limit:
            break
        dest = out_dir / year / (pkg + ".htm")
        if not dest.exists():
            try:
                body = http.get(HTML % (pkg, pkg)).content
            except http.FetchError as e:
                if e.status in (403, 404):  # package without an html rendition
                    continue
                raise
            # govinfo answers HTTP 200 with a "Page Not Found" html page for packages that have no html
            # rendition (about a quarter of the sitemap, mostly pre-1990); a real transcript is a <pre> block.
            if b"<pre" not in body[:20000].lower() or b"Page Not Found" in body[:6000]:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
        n += 1
        size += dest.stat().st_size
        if len(files) < 20:
            files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d hearings, %d bytes" % (n, size)}
