"""Fetch jrc-edgar-emissions-database: EC Joint Research Centre EDGAR 2025 GHG and air-pollutant emissions by country and sector.

Keyless static zips on jeodpp.jrc.ec.europa.eu: one Excel workbook per gas (country x IPCC sector x year, 1970/1990-2024),
plus a _readme.html. Gridded NetCDF and monthly files exist on the same server and are listed as leads, not fetched.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest workbooks, read out of their zips through HTTP Range requests
  limit=None -> every zip below, saved as-is (about 40 MB, resumable); parse the .xlsx files in a later stage
"""

from pathlib import Path

from ofd import http

BASE = "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/EDGAR/datasets/EDGAR_2025_GHG/"
ZIPS = [  # (name, approx bytes) smallest first
    "EDGAR_AR5g_F-gases_1990_2024.zip",
    "EDGAR_CO2bio_1970_2024.zip",
    "EDGAR_F-gases_1990_2024.zip",
    "IEA_EDGAR_CO2_1970_2024.zip",
    "EDGAR_CH4_1970_2024.zip",
    "EDGAR_NOx_1970_2024.zip",
    "EDGAR_N2O_1970_2024.zip",
    "EDGAR_PM2.5_1970_2024.zip",
    "EDGAR_AR5_GHG_1970_2024.zip",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is None:
        for name in ZIPS:
            dest = out_dir / name
            if not dest.exists():
                http.download(BASE + name, dest)
            files.append(str(dest))
        return {"files": files, "records": len(files), "notes": "zips saved as-is; each holds one .xlsx"}
    for name in ZIPS[:limit]:
        z = http.open_remote_zip(BASE + name)
        for member in z.namelist():
            if member.lower().endswith(".xlsx"):
                dest = out_dir / member
                with z.open(member) as src:
                    dest.write_bytes(src.read())
                files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "workbooks extracted from remote zips"}
