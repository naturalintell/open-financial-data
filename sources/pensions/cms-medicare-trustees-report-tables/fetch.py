"""Fetch cms-medicare-trustees-report-tables: Medicare Trustees Reports (HI and SMI trust funds) and supplementary tables.

Link discovery on https://www.cms.gov/data-research/statistics-trends-and-reports/trustees-report-trust-funds (re-read every run):
  /oact/tr/{YYYY}                                      the full Trustees Report PDF for that year (served directly)
  /files/document/{YYYY}-medicare-trustees-report.pdf  report PDFs linked by file
  /files/zip/{YYYY}-expanded-...tables-figures.zip     expanded and supplementary tables and figures (xlsx)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files (reports first, newest first), files over 8 MB skipped
  limit=None -> every report and table zip (resumable: existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGE = "https://www.cms.gov/data-research/statistics-trends-and-reports/trustees-report-trust-funds"
HREF = re.compile(r'href="([^"#]+)"')


def _links():
    html = http.get_text(PAGE)
    reports, tables, seen = [], [], set()
    for h in HREF.findall(html):
        url = urllib.parse.urljoin(PAGE, h.replace("&amp;", "&"))
        if url in seen:
            continue
        m = re.search(r"/oact/tr/(\d{4})$", url)
        if m:
            seen.add(url)
            reports.append((url, "medicare-trustees-report-%s.pdf" % m.group(1)))
        elif re.search(r"/files/document/\d{4}-medicare-trustees-report\.pdf$", url):
            seen.add(url)
            reports.append((url, url.rsplit("/", 1)[1]))
        elif re.search(r"/files/zip/\d{4}-expanded.*\.zip$", url):
            seen.add(url)
            tables.append((url, url.rsplit("/", 1)[1]))
    reports.sort(key=lambda x: x[1], reverse=True)
    tables.sort(key=lambda x: x[1], reverse=True)
    return reports + tables


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for url, name in _links():
        if limit is not None and n >= limit:
            break
        dest = out_dir / name
        if not dest.exists():
            if limit is not None and (http.content_length(url) or 0) > 8 << 20:
                continue
            http.download(url, dest, timeout=300)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d report PDFs / table zips" % n}
