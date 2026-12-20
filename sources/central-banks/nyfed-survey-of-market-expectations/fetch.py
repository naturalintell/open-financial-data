"""Fetch nyfed-survey-of-market-expectations: NY Fed Survey of Market Expectations (SME) and Survey of Primary Dealers (SPD).

Before each FOMC meeting the New York Fed polls primary dealers (and since 2014 a wider set of market participants) on the
expected policy rate path, balance-sheet changes, inflation, GDP and unemployment, and the probability of each outcome. The
survey questionnaires and results are published as PDFs per meeting (2011 on), and anonymised respondent-level data as xlsx
from 2023. The page lists about 460 files under /medialibrary/media/markets/survey/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest files (the xlsx data files come first)
  limit=None -> every PDF and xlsx linked from the page (resumable: existing files skipped)
"""

import html as _html
import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

PAGE = "https://www.newyorkfed.org/markets/market-intelligence/survey-of-market-expectations"


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    page = http.get_text(PAGE)
    links = []
    for h in re.findall(r'href="([^"]*/medialibrary/media/markets/survey/[^"]+\.(?:pdf|xlsx))[^"]*"', page, re.I):
        u = urljoin(PAGE, _html.unescape(h)).split("?")[0]
        if u not in links:
            links.append(u)
    links.sort(key=lambda u: (u.endswith(".xlsx"), u.rsplit("/", 2)[-2]), reverse=True)
    files, total = [], 0
    for u in links[:limit] if limit else links:
        dest = out / "_".join(u.rsplit("/", 2)[-2:])
        if not dest.exists():
            try:
                http.download(u, dest)
            except http.FetchError:
                continue
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files[:20], "records": len(files), "notes": "%d of %d linked files, %d bytes" % (len(files), len(links), total)}
