"""Fetch uk-audit-scotland-reports: Audit Scotland and Accounts Commission publications (audit.scot): annual audit
reports of every Scottish council, NHS board, college, integration joint board and central-government body,
plus national performance audits, local-government overviews and financial-overview reports.

Route (keyless, robots.txt disallows only Drupal internals):
  https://audit.scot/sitemap.xml?page=1..N       lists every page; publications are /publications/<slug>
  publication page -> href="/uploads/docs/<...>.pdf"  (report PDF, sometimes with a supplement)

  limit=N    -> sample mode: N publications spread evenly across the sorted list (2006 to present)
  limit=None -> every publication: html/<slug>.html and pdf/<slug>/<file>.pdf (resumable)
"""

import re
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

BASE = "https://audit.scot"
LOC = re.compile(r"<loc>([^<]+)</loc>")
PDF = re.compile(r'href="(/uploads/docs/[^"]+\.pdf)"', re.I)


def _publication_urls():
    urls, page = [], 1
    while page < 40:
        try:
            xml = http.get_text("%s/sitemap.xml?page=%d" % (BASE, page))
        except http.FetchError as e:
            if e.status in (400, 404):
                break
            raise
        locs = LOC.findall(xml)
        if not locs:
            break
        urls += [u for u in locs if "/publications/" in u]
        page += 1
    return sorted(set(urls))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    urls = _publication_urls()
    if not urls:
        raise http.FetchError("no publications in the audit.scot sitemap (layout changed?)", None, BASE)
    if limit is not None:
        step = max(1, len(urls) // max(1, limit))
        urls = urls[::step][:limit]
    files, n, npdf, nbytes = [], 0, 0, 0
    for u in urls:
        slug = u.rsplit("/publications/", 1)[1].strip("/")[:150]
        page = out_dir / "html" / (slug + ".html")
        try:
            if page.exists():
                html = page.read_text(encoding="utf-8", errors="replace")
            else:
                html = http.get_text(u)
                page.write_text(html, encoding="utf-8")
        except http.FetchError as e:
            if e.status in (404, 410):
                continue
            raise
        n += 1
        if len(files) < 20:
            files.append(str(page))
        for p in sorted(set(PDF.findall(html))):
            dest = out_dir / "pdf" / slug / unquote(p.rsplit("/", 1)[1])
            if dest.exists():
                npdf += 1
                continue
            try:
                info = http.download(BASE + quote(p, safe="/%"), dest, resume=False, retries=2, timeout=180)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            npdf += 1
            nbytes += info["bytes"]
            if len(files) < 20:
                files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d publications, %d PDFs, %d bytes downloaded this run" % (n, npdf, nbytes)}
