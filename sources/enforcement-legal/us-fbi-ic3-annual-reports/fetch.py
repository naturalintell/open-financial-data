"""Fetch us-fbi-ic3-annual-reports: FBI Internet Crime Complaint Center annual, elder-fraud and cryptocurrency reports (PDF).

fetch(out_dir, limit=None):
  limit=N    -> sample: the N most recent PDFs
  limit=None -> every report linked from the IC3 reports page plus the 2011-2014 reports under /Media/PDF/AnnualReport/; skips files already present
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.ic3.gov/AnnualReport/Reports"
OLD = "https://www.ic3.gov/Media/PDF/AnnualReport/%d_IC3Report.pdf"


def discover():
    html = http.get_text(INDEX)
    urls = {}
    for href in set(re.findall(r'href="([^"]+\.pdf)"', html)):
        url = href if href.startswith("http") else "https://www.ic3.gov" + href
        urls[url.rsplit("/", 1)[1]] = url
    for y in range(2011, 2015):
        urls.setdefault("%d_IC3Report.pdf" % y, OLD % y)
    return dict(sorted(urls.items(), key=lambda kv: kv[0], reverse=True))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = discover()
    names = list(urls)[:limit] if limit else list(urls)
    files, total = [], 0
    for name in names:
        dest = out_dir / name
        if not dest.exists():
            try:
                http.download(urls[name], dest, timeout=300)
            except http.FetchError:
                continue
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d of %d PDFs, %d bytes" % (len(files), len(urls), total)}
