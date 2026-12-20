"""Fetch census-school-district-finances: Census Annual Survey of School System Finances (Form F-33), district level.

Keyless files on www2.census.gov/programs-surveys/school-finances/:
  tables/<yyyy>/secondary-education-finance/elsec<yy>.txt    one row per school district: revenue by source
                                                             (federal, state, local), expenditure by function, debt,
                                                             assets (CSV with a header row)
  .../elsec<yy>f.txt, elsec<yy>t.txt                         the same districts with flag / fiscal-detail variants
  data/api_dataset/GOVSSCHFINTIMESERIES.zip                  the Census API time series (pipe-delimited, 2012+: US,
                                                             state, county and district rows)
The year folders are discovered from the directory listings, so new years are picked up. Excel copies are skipped
(same numbers as the text files).

  limit=N    -> sample mode: the *.txt files of the newest N year folders (first 1 MB each) plus the first 1 MB of
                the time-series member read through HTTP Range
  limit=None -> every *.txt file of every year (1992 onward) and the whole time-series zip, resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/school-finances/"
TS = BASE + "data/api_dataset/GOVSSCHFINTIMESERIES.zip"


def _years():
    t = http.get_text(BASE + "tables/")
    return sorted({m for m in re.findall(r'href="(\d{4})/"', t) if int(m) >= 1992}, reverse=True)


def _txt_files(year):
    u = "%stables/%s/secondary-education-finance/" % (BASE, year)
    t = http.get_text(u)
    return [(u + f) for f in re.findall(r'href="([^"?/][^"]*\.txt)"', t) if not f.startswith("http")]


def _cut(path):
    b = path.read_bytes()
    path.write_bytes(b[: b.rfind(b"\n") + 1])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    years = _years()
    if not years:
        raise http.FetchError("no year folders found", None, BASE + "tables/")
    files, records = [], 0
    if limit is not None:
        years = years[:limit]
    for y in years:
        for u in _txt_files(y):
            dest = out_dir / y / u.rsplit("/", 1)[1]
            if limit is not None or not dest.exists():
                info = http.download(u, dest, max_bytes=1 << 20 if limit is not None else None, resume=False)
                if info["truncated"]:
                    _cut(dest)
            files.append(str(dest))
    ts = out_dir / "GOVSSCHFINTIMESERIES.zip"
    if limit is None:
        if not ts.exists():
            http.download(TS, ts)
        files.append(str(ts))
    else:
        z = http.open_remote_zip(TS)
        dest = out_dir / "GOVSSCHFINTIMESERIES.sample.dat"
        with z.open("GOVSSCHFINTIMESERIES.dat") as fh:
            dest.write_bytes(fh.read(1 << 20))
        _cut(dest)
        files.append(str(dest))
    if limit is not None:
        records = sum(Path(f).read_bytes().count(b"\n") for f in files)
    return {"files": files, "records": records, "notes": "%d files" % len(files)}
