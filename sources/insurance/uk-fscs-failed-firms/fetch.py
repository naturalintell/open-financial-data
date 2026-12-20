"""Fetch uk-fscs-failed-firms: FSCS failed firms and press releases.

Method: read the site's XML sitemap (listed in robots.txt), keep the URLs that match the wanted sections,
save each page's raw HTML (resumable: existing files are skipped).
  limit=N    -> sample mode: the N most recently modified matching pages
  limit=None -> every matching page
"""

import json
import re
from pathlib import Path

from ofd import http

SITEMAPS = ["https://www.fscs.org.uk/sitemap.xml"]
INCLUDE = re.compile(r"fscs\.org\.uk/(making-a-claim/failed-firms|media/press)/")
URL_RE = re.compile(r"<url>\s*<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]*)</lastmod>)?")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    rows = []
    for sm in SITEMAPS:
        xml = http.get_text(sm, timeout=120)
        rows.extend((u.strip(), (m or "")) for u, m in URL_RE.findall(xml) if INCLUDE.search(u))
    rows = list(dict(rows).items())
    rows.sort(key=lambda r: r[1], reverse=True)
    index = out_dir / "pages.jsonl"
    files, n, errors = [str(index)], 0, 0
    with open(index, "w", encoding="utf-8") as fh:
        for url, lastmod in rows:
            if limit is not None and n >= limit:
                break
            name = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("://", 1)[1].strip("/"))[:180] + ".html"
            dest = out_dir / "html" / name
            if not (dest.exists() and dest.stat().st_size > 0):
                try:
                    dest.write_text(http.get_text(url), encoding="utf-8")
                except Exception:
                    errors += 1
                    continue
            files.append(str(dest))
            fh.write(json.dumps({"url": url, "lastmod": lastmod, "file": name}) + "\n")
            n += 1
    return {"files": files, "records": n, "notes": "%d matching pages in the sitemap, %d errors" % (len(rows), errors)}
