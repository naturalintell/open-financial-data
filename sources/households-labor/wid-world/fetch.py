"""Fetch wid-world: World Inequality Database bulk download (all countries, all variables).

https://wid.world/bulk_download/wid_all_data.zip (about 820 MB) holds, semicolon separated:
  WID_countries.csv            country / region codes and names
  WID_data_{ISO2}.csv          one file per country or region: country;variable;percentile;year;value;age;pop;data_quality
  WID_metadata_{ISO2}.csv      per country variable metadata: method, source, extrapolation notes (text)
  (also WID_data_metadata / variable dictionaries)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of WID_data_US.csv and WID_metadata_US.csv, plus WID_countries.csv,
                read through HTTP Range from inside the remote zip
  limit=None -> download the whole zip, resumable
"""

import io
from pathlib import Path

from ofd import http

URL = "https://wid.world/bulk_download/wid_all_data.zip"
SAMPLE_MEMBERS = ["WID_countries.csv", "WID_data_US.csv", "WID_metadata_US.csv"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "wid_all_data.zip"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": 0, "notes": "whole bulk zip"}
    z = http.open_remote_zip(URL)
    files, rows = [], 0
    names = set(z.namelist())
    for member in SAMPLE_MEMBERS:
        if member not in names:
            continue
        dest = out_dir / member
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d members in the full zip" % len(names)}
