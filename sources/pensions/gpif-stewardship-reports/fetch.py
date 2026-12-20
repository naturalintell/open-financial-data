"""Fetch gpif-stewardship-reports: Japan GPIF's stewardship, proxy-voting and ESG documents.

GPIF (Government Pension Investment Fund, the world's largest pension fund) publishes its Stewardship
Principles and Proxy Voting Principles, annual Stewardship Activities Reports (which summarise proxy voting
by its external managers and engagement themes), the Japan Stewardship Code endorsement, ESG-issue
surveys of asset managers, TCFD/sustainability-disclosure "excellent reports" selections and GRESB notes.
All are PDFs linked from the English stewardship page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N linked PDFs
  limit=None -> every PDF linked from the pages below (existing files skipped)
"""

import re
from pathlib import Path
from urllib.parse import quote, unquote, urljoin

from ofd import http

PAGES = [
    "https://www.gpif.go.jp/en/investment/stewardship-activities.html",
    "https://www.gpif.go.jp/en/investment/",
]
LINK = re.compile(r'href="([^"]+\.pdf)"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = []
    for p in PAGES:
        for m in LINK.findall(http.get_text(p)):
            u = urljoin(p, m)
            if "/en/" in u and u not in urls:
                urls.append(u)
    files, notes = [], []
    for u in urls[: (limit if limit else len(urls))]:
        dest = out_dir / unquote(u.rsplit("/", 1)[-1]).replace(" ", "_")
        if not dest.exists():
            try:
                http.download(quote(unquote(u), safe=":/"), dest)
            except http.FetchError as e:
                notes.append("%s: HTTP %s" % (dest.name, e.status))
                continue
        files.append(str(dest))
    return {"files": files[:40], "records": len(files), "notes": "%d PDFs linked; %s" % (len(urls), "; ".join(notes) or "no errors")}
