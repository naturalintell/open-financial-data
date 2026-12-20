"""Fetch pbgc-data: PBGC open data sets and annual Pension Insurance Data Tables / Data Books.

Link discovery (no fixed file list; pages are re-read every run):
  https://www.pbgc.gov/open/index                         machine-readable data sets (xlsx): single-employer plan
        list, multiemployer plan list, trusteed plans, financial assistance payments, terminations/mergers/
        insolvencies, state-by-state amounts in pay
  https://www.pbgc.gov/about/reports/pension-insurance-data   data tables 2010-present (xlsx + pdf), data books 1996-2009 (pdf)
  https://www.pbgc.gov/employers-practitioners/multiemployer/datasets-reports   multiemployer datasets and reports
Every linked .xlsx/.csv/.pdf under pbgc.gov/sites/default/files is saved raw.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N linked files, skipping any larger than 8 MB
  limit=None -> every linked file (resumable: existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGES = [
    "https://www.pbgc.gov/open/index",
    "https://www.pbgc.gov/about/reports/pension-insurance-data",
    "https://www.pbgc.gov/employers-practitioners/multiemployer/datasets-reports",
]
HREF = re.compile(r'href="([^"#]+\.(?:xlsx|xls|csv|pdf))"', re.I)


def _links():
    seen, out = set(), []
    for page in PAGES:
        try:
            html = http.get_text(page)
        except http.FetchError:
            continue
        for h in HREF.findall(html):
            url = urllib.parse.urljoin(page, h.replace("&amp;", "&"))
            if "pbgc.gov/sites/default/files" not in url or url in seen:
                continue
            if page.endswith("/open/index") and url.lower().endswith(".pdf"):
                continue  # open-data page: take the data sets, not the policy PDFs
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
    return {"files": files[:20], "records": n, "notes": "%d files (%d large skipped in sample mode)" % (n, skipped)}
