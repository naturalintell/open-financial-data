"""Fetch rbi-master-directions: Reserve Bank of India Master Directions (consolidated regulatory instructions to banks,
NBFCs, payment systems, FEMA and others).

rbi.org.in/Scripts/BS_ViewMasterDirections.aspx lists ~370 Master Directions; each is an HTML page at
/Scripts/BS_ViewMasDirections.aspx?id=<n> with the full direction text (capital adequacy, income recognition and asset
classification, KYC, priority-sector lending, NBFC scale-based regulation, ...), updated in place when amended.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N directions by id (descending: newest)
  limit=None -> every direction on the listing page (resumable)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.rbi.org.in/Scripts/"
LIST = BASE + "BS_ViewMasterDirections.aspx"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    html = http.get_text(LIST)
    (out_dir / "listing.html").write_text(html, encoding="utf-8")
    ids = sorted({int(i) for i in re.findall(r"BS_ViewMasDirections\.aspx\?id=(\d+)", html, re.I)}, reverse=True)
    if limit is not None:
        ids = ids[:limit]
    files, n = [str(out_dir / "listing.html")], 0
    for i in ids:
        dest = out_dir / "docs" / ("%d.html" % i)
        if not dest.exists():
            try:
                http.download("%sBS_ViewMasDirections.aspx?id=%d" % (BASE, i), dest, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d directions listed on the index page" % len(ids)}
