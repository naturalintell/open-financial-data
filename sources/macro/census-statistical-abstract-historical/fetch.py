"""Fetch census-statistical-abstract-historical: Statistical Abstract of the United States (1878-2011 editions) and
Historical Statistics of the United States, Colonial Times to 1970 (Bicentennial Edition, 1975), as published PDFs.

The Census index https://www.census.gov/library/publications/time-series/statistical_abstracts.html lists one page per
edition; each edition page links its PDF files on www2.census.gov (one file for early years, several chapter files later).
The Historical Statistics page links chapter PDFs (parts 1 and 2) and zips.

fetch(out_dir, limit=None)
  limit=N    -> the N editions spread evenly across 1878-2011, first PDF of each (capped at 4 MB), plus the first
                Historical Statistics chapter PDF
  limit=None -> every PDF of every edition plus all Historical Statistics chapter PDFs (resumable)
"""

import re
from pathlib import Path

from ofd import http

ROOT = "https://www.census.gov"
INDEX = ROOT + "/library/publications/time-series/statistical_abstracts.html"
HIST = ROOT + "/library/publications/1975/compendia/hist_stats_colonial-1970.html"
PDF = re.compile(r'href="((?://www2\.census\.gov|/)[^"]+\.pdf)"')


def _abs(u):
    return ("https:" + u) if u.startswith("//") else (ROOT + u if u.startswith("/") else u)


def _editions():
    html = http.get_text(INDEX)
    pages = []
    for m in re.findall(r'href="(/library/publications/\d{4}/compendia/[^"]*statab[^"]*\.html)"', html):
        if m not in pages:
            pages.append(m)
    return pages


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = _editions()
    if limit is not None:
        step = max(1, len(pages) // max(1, limit))
        pages = pages[::step][:limit]
    files, n = [], 0
    jobs = []
    for p in pages:
        for u in dict.fromkeys(PDF.findall(http.get_text(ROOT + p))):
            jobs.append(u)
            if limit is not None:
                break  # sample: one PDF per edition
    hist = list(dict.fromkeys(u for u in PDF.findall(http.get_text(HIST)) if "hist_stats" in u))
    hist.sort(key=lambda u: "corrections" in u)  # real chapters before the one-page corrections sheet
    jobs += hist[:1] if limit is not None else hist
    for u in jobs:
        dest = out_dir / re.sub(r"^.*/library/publications/", "", _abs(u)).replace("/", "__")
        if not dest.exists():
            http.download(_abs(u), dest, max_bytes=4_000_000 if limit is not None else None)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d PDFs from %d editions" % (n, len(pages))}
