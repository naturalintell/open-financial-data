"""Fetch epa-rsei: EPA Risk-Screening Environmental Indicators (RSEI) public release data, v2312 (reporting years 1988-2022).

RSEI turns TRI releases into toxicity-weighted modelled exposure scores. The public release zip holds ten CSV tables:
facility, chemical, submissions (TRI form-level records), releases (release-by-media), elements (the per-grid-cell x
release modelled score, 1.2 GB uncompressed), offsite transfers, NAICS, media, category and MCL code tables.
Served as static files from gaftp.epa.gov (no key). Older versions (v236..v2311) sit in /Older_Versions/ and are leads.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of each of the ten CSVs (including the 1.2 GB elements table, which Range reads keep cheap)
  limit=None -> the complete 448 MB zip, saved as-is (resumable)
"""

import io
from pathlib import Path

from ofd import http

URL = "https://gaftp.epa.gov/rsei/Current_Version/V2312_RY2022/Public_Release_Data/RSEIv2312_Public_Release_Data.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "RSEIv2312_Public_Release_Data.zip"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": 1, "notes": "complete zip saved; unzip for the ten CSV tables"}
    z = http.open_remote_zip(URL)
    files, rows = [], 0
    for name in z.namelist():
        if not name.endswith(".csv"):
            continue
        dest = out_dir / name
        with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += i > 0
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "first %d rows of each table read by Range request" % limit}
