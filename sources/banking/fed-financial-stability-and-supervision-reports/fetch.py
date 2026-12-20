"""Fetch fed-financial-stability-and-supervision-reports: the Fed's semiannual Financial Stability Report (FSR)
and Supervision and Regulation Report (S&R), plus the Vice Chair for Supervision testimony that accompanies the latter.

Both landing pages link the full-report PDFs (2018 onward). The landing pages also link per-report HTML
pages (accessibility tables, purpose and framework); those are saved too.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest PDFs (mixed FSR and S&R)
  limit=None -> every PDF and landing page, skipping files that exist
"""

import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

BASE = "https://www.federalreserve.gov"
PAGES = {
    "fsr": BASE + "/publications/financial-stability-report.htm",
    "sr": BASE + "/publications/supervision-and-regulation-report.htm",
}
PDF = re.compile(r'href="([^"]+\.pdf)"')
HTML = re.compile(r'href="(/publications/\d{4}-[a-z]+-(?:financial-stability|supervision-and-regulation)-report[^"]*\.htm)"')


def _date_key(url):
    m = re.search(r"(20\d{6}|20\d{4}|\d{8})", url)
    return m.group(1).ljust(8, "0") if m else "0"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pdfs, htmls = {}, {}
    for kind, url in PAGES.items():
        html = http.get_text(url)
        (out_dir / ("landing-%s.html" % kind)).write_text(html, encoding="utf-8")
        for h in PDF.findall(html):
            full = urljoin(BASE, h)
            if "/publications/files/" in full or "/testimony/files/" in full:
                pdfs[full] = kind
        for h in HTML.findall(html):
            htmls[urljoin(BASE, h)] = kind
    order = sorted(pdfs, key=_date_key, reverse=True)
    if limit is not None:
        order = order[:limit]
    files = [str(out_dir / ("landing-%s.html" % k)) for k in PAGES]
    for url in order:
        dest = out_dir / pdfs[url] / Path(url).name
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            http.download(url, dest, max_bytes=60_000_000)
        files.append(str(dest))
    n_html = 0
    if limit is None:
        for url in sorted(htmls):
            dest = out_dir / htmls[url] / Path(url).name
            dest.parent.mkdir(exist_ok=True)
            if not dest.exists():
                dest.write_text(http.get_text(url), encoding="utf-8")
            files.append(str(dest))
            n_html += 1
    return {"files": files, "records": len(order) + n_html, "notes": "%d pdfs, %d html pages" % (len(order), n_html)}
