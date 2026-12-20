"""Fetch frbsf-monetary-policy-surprises: FOMC announcement monetary policy surprises (Bauer and Swanson, updated by the SF Fed).

One row per FOMC announcement: the raw surprise (first principal component of 30-minute changes in money-market futures
rates covering the next four quarters) and the orthogonalized surprise (cleaned of predictable information), 2012 onward.
The xlsx adds the per-announcement futures-rate changes and the meeting list. The page and both files are keyless.

fetch(out_dir, limit=None)
  limit is ignored (two small files plus the page text); always the full dataset
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.frbsf.org/research-and-insights/data-and-indicators/monetary-policy-surprises/"
FALLBACK = [
    "https://www.frbsf.org/wp-content/uploads/chart1-monetary-policy-surprises.csv",
    "https://www.frbsf.org/wp-content/uploads/monetary-policy-surprises-data.xlsx",
]


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    links = re.findall(r'href="(https?://[^"]*/wp-content/uploads/[^"]*(?:surprises)[^"]*\.(?:csv|xlsx))', html)
    links = [l.split("?")[0] for l in links] or FALLBACK
    (out / "page.html").write_text(html, encoding="utf-8")
    files, rows = [], 0
    for u in dict.fromkeys(links):
        dest = out / u.rsplit("/", 1)[-1]
        http.download(u, dest, resume=False)
        files.append(str(dest))
        if dest.suffix == ".csv":
            rows += max(dest.read_text(encoding="utf-8-sig").count("\n") - 1, 0)
    return {"files": files, "records": rows, "notes": "%d files, %d FOMC announcements" % (len(files), rows)}
