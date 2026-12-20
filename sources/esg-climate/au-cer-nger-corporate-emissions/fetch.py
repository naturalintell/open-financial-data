"""Fetch au-cer-nger-corporate-emissions: Australia's National Greenhouse and Energy Reporting (NGER) published data
from the Clean Energy Regulator: scope 1 / scope 2 emissions and net energy by controlling corporation (ABN/ACN),
plus electricity-sector facility emissions and generation, 2012-13 to latest year.

The regulator's year pages list /document/<slug> links; a slug serves an XLSX and its twin "<slug>-0" serves the raw CSV.
(CER's newer "Data Services" platform exposes the same data by API/Parquet but is still beta.)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest reporting years
  limit=None -> every year since 2012-13 (resumable: existing files are skipped)
"""

import datetime as dt
import re
import time
from pathlib import Path

from ofd import http

ROOT = "https://cer.gov.au"
PAGES = [
    "/markets/reports-and-data/nger-reporting-data-and-registers/corporate-emissions-and-energy-data-%s",
    "/markets/reports-and-data/nger-reporting-data-and-registers/electricity-sector-emissions-and-generation-data-%s",
]
FIRST_YEAR = 2012
PAUSE = 1.5  # cer.gov.au answers HTTP 429 to bursts; stay well under its limit


def _years():
    y = dt.date.today().year
    while y >= FIRST_YEAR:
        yield "%d-%02d" % (y - 1, y % 100)
        y -= 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, years = [], 0
    for fy in _years():
        found = False
        for page in PAGES:
            try:
                time.sleep(PAUSE)
                html = http.get_text(ROOT + page % fy, retries=6)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            found = True
            for slug in sorted(set(re.findall(r'href="/document/([^"#?]+)"', html))):
                dest_base = out_dir / fy / slug
                existing = list(dest_base.parent.glob(slug + ".*")) if dest_base.parent.exists() else []
                if existing:
                    files.append(str(existing[0]))
                    continue
                time.sleep(PAUSE)
                r = http.get(ROOT + "/document/" + slug, retries=6)
                ext = ".csv" if "csv" in r.headers.get("content-type", "") else ".xlsx"
                dest_base.parent.mkdir(parents=True, exist_ok=True)
                dest = dest_base.with_name(slug + ext)
                dest.write_bytes(r.content)
                files.append(str(dest))
        if found:
            years += 1
        if limit is not None and years >= limit:
            break
    return {"files": files[:30], "records": len(files), "notes": "%d files over %d reporting years" % (len(files), years)}
