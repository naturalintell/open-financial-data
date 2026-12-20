"""Fetch fed-z1-financial-accounts: Federal Reserve Z.1 Financial Accounts of the United States.

The Board publishes the whole release as one zip of a single long-format CSV (Z1.csv: one row per
series x date, with the series description repeated on every row), plus XML and JSON editions.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N CSV rows, read from inside the remote zip with HTTP Range
  limit=None -> download FRB_Z1_csv.zip (about 64 MB) in full, resumable
"""

from pathlib import Path

from ofd import http

ZIP_URL = "https://www.federalreserve.gov/releases/z1/data/FRB_Z1_csv.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "FRB_Z1_csv.zip"
        if not dest.exists():
            http.download(ZIP_URL, dest)
        return {"files": [str(dest)], "records": 0, "notes": "full zip downloaded; Z1.csv inside is about 3.3 GB uncompressed"}
    z = http.open_remote_zip(ZIP_URL)
    out = out_dir / "Z1_sample.csv"
    n = 0
    with z.open("Z1.csv") as src, open(out, "wb") as dst:
        for line in src:
            dst.write(line)
            if n >= limit:  # header + limit rows
                break
            n += 1
    return {"files": [str(out)], "records": n, "notes": "first %d rows of Z1.csv (header excluded)" % n}
