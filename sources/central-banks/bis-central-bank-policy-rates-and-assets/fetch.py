"""Fetch bis-central-bank-policy-rates-and-assets: BIS data portal datasets WS_CBPOL (policy rates) and WS_CBTA (central bank total assets).

Each is a flat CSV zip under https://data.bis.org/static/bulk/ (4 MB zipped, ~0.5 GB and ~0.27 GB unzipped,
because every row repeats long series-level descriptions).

fetch(out_dir, limit=None)
  limit=N    -> first N CSV rows of each dataset, read from the remote zip with Range requests
  limit=None -> both zips downloaded (resumable) and extracted to CSV
"""

import zipfile
from pathlib import Path

from ofd import http

BASE = "https://data.bis.org/static/bulk/WS_%s_csv_flat.zip"
DATASETS = ["CBPOL", "CBTA"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, notes = [], 0, []
    for name in DATASETS:
        out_csv = out_dir / (name + ".csv")
        url = BASE % name
        if limit:
            z = http.open_remote_zip(url)
            member = [m for m in z.namelist() if m.lower().endswith(".csv")][0]
            n = 0
            with z.open(member) as src, open(out_csv, "wb") as dst:
                for line in src:
                    dst.write(line)
                    n += 1
                    if n > limit:  # header + limit rows
                        break
            n -= 1
        else:
            dest = out_dir / ("WS_%s_csv_flat.zip" % name)
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            with zipfile.ZipFile(dest) as z:
                member = [m for m in z.namelist() if m.lower().endswith(".csv")][0]
                if not out_csv.exists():
                    with z.open(member) as src, open(out_csv, "wb") as dst:
                        while True:
                            chunk = src.read(1 << 22)
                            if not chunk:
                                break
                            dst.write(chunk)
            with open(out_csv, "rb") as fh:
                n = sum(1 for _ in fh) - 1
        files.append(str(out_csv))
        rows += n
        notes.append("%s=%d rows" % (name, n))
    return {"files": files, "records": rows, "notes": "; ".join(notes)}
