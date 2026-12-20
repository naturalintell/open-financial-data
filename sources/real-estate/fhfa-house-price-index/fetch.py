"""Fetch fhfa-house-price-index: every file on FHFA's HPI datasets page.

Scrapes https://www.fhfa.gov/data/hpi/datasets for links under /hpi/download/ (monthly master CSV,
quarterly state/metro/US files, annual county/ZIP3/ZIP5/tract files, in csv/txt/xlsx) and downloads each.
  limit=N    -> sample mode: first N files (CSV/TXT preferred), each capped at 1 MB
  limit=None -> all files, whole (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.fhfa.gov/data/hpi/datasets"
BASE = "https://www.fhfa.gov"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    links = sorted(set(re.findall(r'href="(/hpi/download/[^"]+\.(?:csv|txt|xlsx))"', html)))
    # text formats first so samples are readable; xlsx are zip containers
    links.sort(key=lambda p: (p.endswith(".xlsx"), p))
    if limit is not None:
        links = links[:limit]
    files, nbytes = [], 0
    for p in links:
        dest = out_dir / p.replace("/hpi/download/", "").replace("/", "__")
        if not dest.exists():
            http.download(BASE + p, dest, max_bytes=1_000_000 if limit is not None else None)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes" % (len(files), nbytes)}
