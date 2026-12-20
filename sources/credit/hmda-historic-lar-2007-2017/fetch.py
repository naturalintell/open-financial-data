"""Fetch hmda-historic-lar-2007-2017: CFPB archive of the pre-2018 HMDA loan/application register.

One zip per year at files.consumerfinance.gov/hmda-historic-loan-data/, each holding one nationwide
CSV with ~78 fields per application (agency, respondent id, loan type/purpose, amount, action taken,
tract, race/sex/income, denial reasons, rate spread ...). The "codes" variant has numeric codes only
and is 4-5x smaller than the "labels" variant (which repeats a text label next to each code).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N CSV rows of the 2017 file, read through HTTP Range (no full download)
  limit=None -> every year 2007..2017 codes zip, saved as-is (resumable)
"""

import io
from pathlib import Path

from ofd import http

URL = "https://files.consumerfinance.gov/hmda-historic-loan-data/hmda_%d_nationwide_all-records_codes.zip"
YEARS = list(range(2017, 2006, -1))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        z = http.open_remote_zip(URL % 2017)
        name = z.namelist()[0]
        dest = out_dir / "hmda_2017_codes_sample.csv"
        with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1
        return {"files": [str(dest)], "records": max(rows - 1, 0), "notes": "2017 codes CSV, first rows via Range"}
    for y in YEARS:
        dest = out_dir / ("hmda_%d_nationwide_all-records_codes.zip" % y)
        if not dest.exists():
            http.download(URL % y, dest, timeout=600)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "%d yearly zips" % len(files)}
