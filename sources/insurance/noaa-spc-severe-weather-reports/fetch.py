"""Fetch noaa-spc-severe-weather-reports: NOAA Storm Prediction Center historical severe weather database (SVRGIS CSV).

Official CSVs at https://www.spc.noaa.gov/wcm/data/ : tornado (1950-), hail (1955-) and damaging wind (1955-) reports.
Uses the all-years zipped CSVs for hail/wind (1955-latest) and the all-years CSV for tornadoes (actual tornadoes,
one row per tornado). The latest end year is discovered from https://www.spc.noaa.gov/wcm/ so it keeps working.

fetch(out_dir, limit=None)
  limit=N    -> sample: first ~N lines of each file; zips read through http.open_remote_zip (no full download)
  limit=None -> all three full files (zips kept as received, resumable)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.spc.noaa.gov/wcm/data/"


def discover():
    html = http.get_text("https://www.spc.noaa.gov/wcm/")
    names = {}
    for kind in ("hail", "wind"):
        m = sorted(set(re.findall(r"data/(\d{4}-\d{4}_%s\.csv\.zip)" % kind, html)))
        if m:
            names[kind] = m[-1]
    t = sorted(set(re.findall(r"data/(\d{4}-\d{4}_actual_tornadoes\.csv)", html)))
    if t:
        names["actual_tornadoes"] = t[-1]
    return names


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for kind, name in discover().items():
        url = BASE + name
        dest = out_dir / name
        if limit is None:
            if not dest.exists():
                http.download(url, dest, timeout=300)
            files.append(str(dest))
            continue
        if name.endswith(".zip"):
            z = http.open_remote_zip(url)
            member = z.namelist()[0]
            with z.open(member) as fh:
                data = fh.read(limit * 200 + 4096)
            out = out_dir / (kind + "_sample.csv")
        else:
            data = http.get(url, max_bytes=limit * 200 + 4096).content
            out = out_dir / (kind + "_sample.csv")
        data = data[: data.rfind(b"\n") + 1]
        out.write_bytes(data)
        records += max(data.count(b"\n") - 1, 0)
        files.append(str(out))
    return {"files": files, "records": records, "notes": "tornado, hail and wind report files from SPC WCM data directory"}
