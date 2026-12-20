"""Fetch pbgc-actuarial-projections-reports: PBGC actuarial evaluation reports, Projections Reports, ERISA 4010 reports, ME 5-year reports.

Link discovery on PBGC report pages (re-read every run); every linked PDF under /sites/default/files is saved raw:
  https://www.pbgc.gov/about/annual-reports            annual actuarial reports (2016-present) and annual report transmittal letters
  https://www.pbgc.gov/about/reports/projections       Projections Reports (single-employer and multiemployer programmes, 2012-present)
  https://www.pbgc.gov/about/reports/erisa-4010        ERISA section 4010 reports on underfunded plans
  https://www.pbgc.gov/about/reports/multiemployer     multiemployer programme reports

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N PDFs, files over 8 MB skipped
  limit=None -> every linked PDF (resumable: existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGES = [
    "https://www.pbgc.gov/about/annual-reports",
    "https://www.pbgc.gov/about/reports/projections",
    "https://www.pbgc.gov/about/reports/erisa-4010",
    "https://www.pbgc.gov/about/reports/multiemployer",
]
HREF = re.compile(r'href="([^"#]+\.pdf)"', re.I)


def _links():
    seen, out = set(), []
    for page in PAGES:
        html = http.get_text(page)
        for h in HREF.findall(html):
            url = urllib.parse.urljoin(page, h.replace("&amp;", "&"))
            if "pbgc.gov/sites/default/files" in url and url not in seen:
                seen.add(url)
                out.append(url)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, skipped = [], 0, 0
    for url in _links():
        if limit is not None and n >= limit:
            break
        name = urllib.parse.unquote(url.split("/sites/default/files/", 1)[1]).replace("/", "__")
        dest = out_dir / name
        if not dest.exists():
            if limit is not None and (http.content_length(url) or 0) > 8 << 20:
                skipped += 1
                continue
            try:
                http.download(url, dest, timeout=300)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d PDFs (%d large skipped in sample mode)" % (n, skipped)}
