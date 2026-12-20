"""Fetch epa-aqs-airdata: EPA AQS "AirData" pre-generated air quality files (monitors, sites, annual and daily summaries).

Keyless static zips of CSV at https://aqs.epa.gov/aqsweb/airdata/. Per year 1980-present:
  annual_conc_by_monitor_YYYY, annual_aqi_by_county_YYYY, annual_aqi_by_cbsa_YYYY, daily_aqi_by_county_YYYY,
  daily_aqi_by_cbsa_YYYY and daily_<param>_YYYY for the criteria pollutants (PM2.5 88101, PM2.5 non-FRM 88502,
  ozone 44201, SO2 42401, CO 42101, NO2 42602, PM10 81102), plus the reference tables aqs_sites and aqs_monitors.
Hourly files (hourly_<param>_YYYY, 70+ MB each) are deliberately left out; see source.json leads.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the CSV inside three zips (sites, 2023 annual monitor summary, 2023 daily PM2.5)
  limit=None -> every zip, saved as-is (resumable; years that do not exist for a pollutant are skipped)
"""

import datetime
import io
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://aqs.epa.gov/aqsweb/airdata/"
REFERENCE = ["aqs_sites", "aqs_monitors"]
YEARLY = [
    "annual_conc_by_monitor",
    "annual_aqi_by_county",
    "annual_aqi_by_cbsa",
    "daily_aqi_by_county",
    "daily_aqi_by_cbsa",
    "daily_88101",
    "daily_88502",
    "daily_44201",
    "daily_42401",
    "daily_42101",
    "daily_42602",
    "daily_81102",
]
FIRST_YEAR = 1980


def _save_head(name, dest_dir, rows):
    """Download one small zip to memory-bounded temp, write the first `rows` lines of its CSV."""
    tmp = dest_dir / (name + ".zip")
    http.download(BASE + name + ".zip", tmp)
    with zipfile.ZipFile(tmp) as z:
        member = z.namelist()[0]
        out = dest_dir / (name + "_head.csv")
        with z.open(member) as src, open(out, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > rows:
                    break
                fh.write(line)
    tmp.unlink()
    return out, rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        for name in ["aqs_sites", "annual_conc_by_monitor_2023", "daily_88101_2023"]:
            out, rows = _save_head(name, out_dir, limit)
            files.append(str(out))
            n += rows
        return {"files": files, "records": n, "notes": "first %d rows of three CSVs read out of their zips" % limit}
    last = datetime.date.today().year
    names = list(REFERENCE) + ["%s_%d" % (p, y) for y in range(FIRST_YEAR, last + 1) for p in YEARLY]
    skipped = 0
    for name in names:
        dest = out_dir / (name + ".zip")
        if dest.exists():
            files.append(str(dest))
            continue
        try:
            http.download(BASE + name + ".zip", dest)
            files.append(str(dest))
        except http.FetchError as e:
            if e.status in (403, 404):
                skipped += 1  # pollutant/year combination not published
                continue
            raise
    return {
        "files": files[:20],
        "records": len(files),
        "notes": "%d zips saved, %d year/pollutant combinations absent" % (len(files), skipped),
    }
