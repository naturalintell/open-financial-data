"""Fetch bis-banking-statistics: BIS international banking statistics (locational and consolidated).

Two bulk "flat CSV" zips from the BIS data portal bulk download page (https://data.bis.org/bulkdownload):
  WS_LBS_D_PUB  Locational banking statistics: cross-border claims and liabilities of banks in ~48
                reporting countries, by currency, instrument, counterparty country and sector, quarterly
  WS_CBS_PUB    Consolidated banking statistics: worldwide consolidated claims of banking groups by
                nationality, immediate and ultimate risk basis, quarterly

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N data rows of each file, read from the remote zip with HTTP Range
                (nothing close to the full 400 MB is downloaded)
  limit=None -> both zips downloaded whole (resumable) into out_dir
"""

import csv
import io
from pathlib import Path

from ofd import http

BASE = "https://data.bis.org/static/bulk/"
DATASETS = ["WS_LBS_D_PUB", "WS_CBS_PUB"]
SCAN_ROWS = 3_000_000  # sample mode gives up looking for observation rows after this many lines


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for ds in DATASETS:
        url = BASE + ds + "_csv_flat.zip"
        if limit is None:
            dest = out_dir / (ds + "_csv_flat.zip")
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        dest = out_dir / (ds + "_sample.csv")
        # The flat files start with a block of series rows that carry no observation (TIME_PERIOD and OBS_VALUE
        # empty), so the sample keeps the header plus the first `limit` rows that do carry an OBS_VALUE.
        with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
            lines = io.TextIOWrapper(src, encoding="utf-8", errors="replace")
            header = next(lines)
            fh.write(header)
            obs_col = next(i for i, h in enumerate(next(csv.reader([header]))) if h.startswith("OBS_VALUE"))
            kept = 0
            for i, line in enumerate(lines):
                if i >= SCAN_ROWS or kept >= limit:
                    break
                row = next(csv.reader([line]), [])
                if len(row) > obs_col and row[obs_col].strip():
                    fh.write(line)
                    kept += 1
            rows += kept
        files.append(str(dest))
    return {
        "files": files,
        "records": rows if limit is not None else 0,
        "notes": "full mode saves the two zips unextracted" if limit is None else "sample rows read through HTTP Range",
    }
