"""Fetch canada-eccc-npri-ghgrp: Environment and Climate Change Canada facility-level pollutant and greenhouse gas
reporting: National Pollutant Release Inventory (NPRI, 1993-present) and Greenhouse Gas Reporting Program (GHGRP, 2004-present).

The ECCC Data Mart (data-donnees.az.ec.gc.ca) is a JSON-backed file browser:
  /api/path_contents?path=<dir>   lists files
  /api/file?path=<file path>      streams a file
Both datasets are directories of CSV files (company and facility names, NPRI/GHGRP ids, NAICS, province, coordinates,
release/disposal/transfer quantities by substance, GHG emissions by gas and by source).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: every file in both directories, each cut after N * 1000 bytes
  limit=None -> every file complete (resumable: existing files are skipped)
"""

from pathlib import Path

from ofd import http

API = "https://data-donnees.az.ec.gc.ca/api/"
DIRS = {
    "npri": "/substances/plansreports/reporting-facilities-pollutant-release-and-transfer-data/"
    "bulk-data-files-for-all-years-releases-disposals-transfers-and-facility-locations",
    "ghgrp": "/substances/monitor/greenhouse-gas-reporting-program-ghgrp-facility-greenhouse-gas-ghg-data",
}


def list_dir(path):
    data = http.get_json(API + "path_contents", params={"path": path})
    entries = [e for e in data["path_contents"] if not e["is_directory"] and not e["name"].startswith(".")]
    csv_stems = {e["name"][:-4] for e in entries if e["name"].endswith(".csv")}
    return [e for e in entries if not (e["name"].endswith(".xlsx") and e["name"][:-5] in csv_stems)]  # xlsx twins of CSVs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files = []
    for key, path in DIRS.items():
        for entry in list_dir(path):
            dest = out_dir / key / entry["name"]
            if not dest.exists():
                http.download(
                    API + "file",
                    dest,
                    params={"path": "/" + entry["path"].lstrip("/")},
                    max_bytes=limit * 1000 if limit else None,
                    timeout=300,
                )
            files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d files%s" % (len(files), " (each cut to a sample)" if limit else "")}
