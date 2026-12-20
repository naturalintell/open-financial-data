"""Fetch census-building-permits: Census Bureau Building Permits Survey (BPS), compiled master data set.

www2.census.gov/econ/bps/Master Data Set/ holds one zip, BPS_Compiled_File_<YYYYMM>.zip, containing a single CSV with
every geography (state, county, metro/CBSA, place, MCD, island areas), every month, monthly and year-to-date rows, permits by
structure size (1 unit, 2, 3-4, 5+): buildings, units and valuation. The per-file archives (State/, County/, Place/...) hold the
same numbers as ~2,700 small text files; the compiled file is the efficient route and is used here.

  limit=N    -> sample mode: first N data rows of the CSV, read from the remote zip with HTTP Range (no full download)
  limit=None -> the whole zip (about 650 MB, resumable), plus the documentation docx and footnote sample
"""

import re
from pathlib import Path

from ofd import http

DIR = "https://www2.census.gov/econ/bps/Master%20Data%20Set/"


def latest_zip():
    names = re.findall(r'href="(BPS_Compiled_File_\d+\.zip)"', http.get_text(DIR))
    if not names:
        raise http.FetchError("no BPS_Compiled_File zip listed in %s" % DIR, None, DIR)
    return sorted(names)[-1]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = latest_zip()
    url = DIR + name
    files = []
    if limit is not None:
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        dest = out_dir / "bps_compiled.sample.csv"
        n = 0
        with z.open(member) as src, open(dest, "wb") as out:
            for line in src:
                out.write(line)
                n += 1
                if n > limit:  # header + limit rows
                    break
        files.append(str(dest))
        return {"files": files, "records": n - 1, "notes": "first rows of %s in %s" % (member, name)}
    dest = out_dir / name
    if not dest.exists():
        http.download(url, dest, timeout=300, retries=5)
    files.append(str(dest))
    docs = out_dir / "Compiled_Data_Documentation.docx"
    if not docs.exists():
        http.download(DIR + "Compiled%20Data%20Documentation.docx", docs)
    files.append(str(docs))
    return {"files": files, "records": 0, "notes": "zip holds one CSV of ~3.6 GB uncompressed; record count not tallied"}
