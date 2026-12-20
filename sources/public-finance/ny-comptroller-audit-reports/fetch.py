"""Fetch ny-comptroller-audit-reports: New York State Comptroller (OSC) audits of local governments (counties,
cities, towns, villages, school districts, fire districts, libraries) and of State agencies, plus the finance reports.

Route (keyless): the Drupal sitemap pages
    https://www.osc.ny.gov/sitemap.xml?page=1..N
list every page. Audit pages match
    /local-government/audits/<type>/<yyyy>/<mm>/<dd>/<slug>   and   /state-agencies/audits/<yyyy>/<mm>/<dd>/<slug>
Each audit page links its report PDF (and often the auditee's response letter), saved with the page HTML.

  limit=N    -> sample mode: N audit pages spread evenly over the sorted list (2014 to present, local and State)
  limit=None -> every audit page: html/<slug>.html and pdf/<slug>/<file>.pdf (resumable: existing files skipped)
"""

import re
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

BASE = "https://www.osc.ny.gov"
LOC = re.compile(r"<loc>([^<]+)</loc>")
AUDIT = re.compile(r"/(?:local-government|state-agencies)/audits/(?:[a-z-]+/)?\d{4}/\d\d/\d\d/[^/]+$")
PDF = re.compile(r'href="([^"]+\.pdf)"', re.I)


def _audit_urls():
    urls, page = [], 1
    while True:
        try:
            xml = http.get_text("%s/sitemap.xml?page=%d" % (BASE, page))
        except http.FetchError as e:
            if e.status in (404, 400):
                break
            raise
        locs = LOC.findall(xml)
        if not locs:
            break
        urls += [u for u in locs if AUDIT.search(u)]
        page += 1
        if page > 40:
            break
    return sorted(set(urls))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    urls = _audit_urls()
    if not urls:
        raise http.FetchError("no audit pages in the OSC sitemap (layout changed?)", None, BASE)
    if limit is not None:
        step = max(1, len(urls) // max(1, limit))
        urls = urls[::step][:limit]
    files, n, npdf, nbytes = [], 0, 0, 0
    for u in urls:
        slug = u.rsplit("/audits/", 1)[1].replace("/", "_")[:150]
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
            if p.startswith("//"):
                p = "https:" + p
            url = p if p.startswith("http") else BASE + p
            if "osc.ny.gov" not in url:
                continue
            dest = out_dir / "pdf" / slug / unquote(url.rsplit("/", 1)[1].split("?")[0])
            if dest.exists():
                npdf += 1
                continue
            try:
                info = http.download(quote(url, safe=":/%?=&"), dest, resume=False, retries=2, timeout=180)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            npdf += 1
            nbytes += info["bytes"]
            if len(files) < 20:
                files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d audit pages, %d PDFs, %d bytes downloaded this run" % (n, npdf, nbytes)}
