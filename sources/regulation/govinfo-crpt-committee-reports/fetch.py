"""Fetch govinfo-crpt-committee-reports: US Congressional Committee Reports (GovInfo collection CRPT), 1995-present.

Discovery uses the public GovInfo sitemaps (no API key):
  /sitemap/CRPT_sitemap_index.xml -> /sitemap/CRPT_{year}_sitemap.xml -> package ids (CRPT-118hrpt1)
Content is the package's HTML text rendering:
  /content/pkg/{package}/html/{package}.htm

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N reports spread across the newest year sitemaps
  limit=None -> every report in every year (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/CRPT_sitemap_index.xml"
PKG = "https://www.govinfo.gov/content/pkg/%s/html/%s.htm"


def _years():
    locs = re.findall(r"<loc>([^<]+)</loc>", http.get_text(INDEX))
    out = []
    for u in locs:
        m = re.search(r"CRPT_(\d{4})_sitemap", u)
        if m:
            out.append((int(m.group(1)), u))
    return sorted(out, reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, count, skipped = [], 0, 0
    for year, url in _years():
        ids = sorted(set(re.findall(r"/app/details/(CRPT-[A-Za-z0-9\-]+)", http.get_text(url))))
        per_year = max(1, (limit or 0) // 3) if limit else None
        for pid in ids[:per_year] if per_year else ids:
            dest = out_dir / str(year) / (pid + ".htm")
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    http.download(PKG % (pid, pid), dest, retries=2)
                except http.FetchError as e:
                    if e.status == 404:  # package without an HTML rendering
                        skipped += 1
                        continue
                    raise
                # GovInfo redirects a missing rendering to its generic error page with HTTP 200;
                # real reports are bare "<html><title>House Report ..." documents.
                with open(dest, "rb") as fh:
                    head = fh.read(400)
                if head.lstrip().startswith(b"<!DOCTYPE") or b"<title>" not in head:
                    dest.unlink()
                    skipped += 1
                    continue
            files.append(str(dest))
            count += 1
            if limit and count >= limit:
                return {"files": files[:20], "records": count, "notes": "sample of %d reports (%d without html)" % (count, skipped)}
    return {"files": files[:20], "records": count, "notes": "%d reports, %d packages without an html rendering" % (count, skipped)}
