"""Fetch ilostat-bulk: ILOSTAT, the ILO's global labour statistics database, one CSV per indicator.

ILOSTAT's bulk-download page (ilostat.ilo.org/data/bulk) sits behind a Cloudflare challenge, but the ILO's own R-plumber data
service behind it serves the same bulk files without a key:
  https://rplumber.ilo.org/metadata/toc/indicator/?lang=en&format=.csv     table of contents: ~1,800 indicator ids with
        n.records, n.ref_area, first/last year, classification, unit, database
  https://rplumber.ilo.org/data/indicator/?id={ID}&lang=en&format=.csv[&timefrom=Y]   all observations of one indicator
        (ref_area, source, indicator, sex, classif1.., time, obs_value, obs_status, notes), ISO3 areas, annual/quarterly/monthly

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the table of contents plus the first N indicators from timefrom=2022 (cut at 2 MB each)
  limit=None -> the table of contents and every indicator in full (resumable: existing files are skipped)
"""

import csv
from pathlib import Path

from ofd import http

TOC = "https://rplumber.ilo.org/metadata/toc/indicator/?lang=en&format=.csv"
DATA = "https://rplumber.ilo.org/data/indicator/"


def _toc(out_dir):
    dest = Path(out_dir) / "toc_indicators.csv"
    http.download(TOC, dest, resume=False)
    with open(dest, encoding="utf-8", newline="") as fh:
        return dest, list(csv.DictReader(fh))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    toc_path, toc = _toc(out_dir)
    files = [str(toc_path)]
    rows = 0
    ids = [r["id"] for r in toc]
    if limit is not None:
        for ind in ids[:limit]:
            dest = out_dir / "indicators" / (ind + ".csv")
            http.download(
                DATA, dest, params={"id": ind, "lang": "en", "format": ".csv", "timefrom": 2022}, max_bytes=2_000_000, resume=False
            )
            rows += max(0, sum(1 for _ in open(dest, encoding="utf-8", errors="replace")) - 1)
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "%d indicators in the table of contents" % len(ids)}
    for ind in ids:
        dest = out_dir / "indicators" / (ind + ".csv")
        if not dest.exists():
            http.download(DATA, dest, params={"id": ind, "lang": "en", "format": ".csv"}, resume=False)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d indicators" % len(ids)}
