"""Fetch calstrs-private-equity-performance: CalSTRS investment disclosures (private equity and real estate performance reports,
ACFRs, asset-liability and benchmark documents).

Link discovery on CalSTRS pages (re-read every run); every linked PDF under /files/ is saved raw:
  /private-equity-portfolio-performance      fund-by-fund private equity performance report (PDF)
  /real-estate-portfolio-performance         real estate strategy report (PDF)
  /annual-comprehensive-financial-report     ACFR PDFs
  /supplementary-investment-information      asset allocation, benchmarks, asset-liability management study

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files, files over 15 MB skipped
  limit=None -> everything linked (resumable: existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.calstrs.com"
PAGES = [
    "/private-equity-portfolio-performance",
    "/real-estate-portfolio-performance",
    "/annual-comprehensive-financial-report",
    "/supplementary-investment-information",
]
HREF = re.compile(r'href="([^"#]*?/files/[^"#]+\.pdf)"', re.I)


def _links():
    seen, out = set(), []
    for page in PAGES:
        html = http.get_text(BASE + page)
        for h in HREF.findall(html):
            url = urllib.parse.urljoin(BASE + page, h.replace("&amp;", "&"))
            if url not in seen:
                seen.add(url)
                out.append(url)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for url in _links():
        if limit is not None and n >= limit:
            break
        name = urllib.parse.unquote(url.rsplit("/", 1)[1]).replace("+", "_")
        dest = out_dir / name
        if not dest.exists():
            if limit is not None and (http.content_length(url) or 0) > 15 << 20:
                continue
            http.download(url, dest, timeout=300)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d files from calstrs.com" % n}
