"""Fetch usda-ers-rural-urban-codes: USDA ERS rural-urban classification codes (county, tract and ZIP level).

Pages (each lists downloadable files under /media/<id>/<name>.csv|xls|xlsx):
  https://www.ers.usda.gov/data-products/rural-urban-continuum-codes          RUCC 1974-2023, county
  https://www.ers.usda.gov/data-products/rural-urban-commuting-area-codes     RUCA 1990-2020, census tract and ZIP
  https://www.ers.usda.gov/data-products/urban-influence-codes                UIC 1993-2024, county
  https://www.ers.usda.gov/data-products/county-typology-codes                economic-dependence typology 1979-2025, county

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest csv of each page, cut to its header plus N rows (Range request)
  limit=None -> every csv/xls/xlsx linked on the four pages (all vintages), resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

SITE = "https://www.ers.usda.gov"
PAGES = ["rural-urban-continuum-codes", "rural-urban-commuting-area-codes", "urban-influence-codes", "county-typology-codes"]


def _files(page):
    html = http.get_text("%s/data-products/%s" % (SITE, page))
    seen, out = set(), []
    for href in re.findall(r'href="(/media/\d+/[^"?]+\.(?:csv|xlsx?|zip))(?:\?[^"]*)?"', html, re.I):
        if href not in seen:
            seen.add(href)
            out.append(href)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for page in PAGES:
        links = _files(page)
        if limit is not None:
            links = [l for l in links if l.lower().endswith(".csv")][:1]
        for href in links:
            name = href.rsplit("/", 1)[1]
            dest = out_dir / ("%s__%s" % (page, name))
            url = SITE + href
            if limit is not None:
                raw = http.get(url, max_bytes=max(3000, limit * 400)).content
                lines = raw.decode("utf-8-sig", errors="replace").split("\n")[: limit + 1]
                dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
                rows += len(lines) - 1
            elif not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
    return {"files": files, "records": rows, "notes": "pages: %s" % ", ".join(PAGES)}
