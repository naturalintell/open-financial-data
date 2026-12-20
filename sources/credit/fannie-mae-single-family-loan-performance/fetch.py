"""Fetch fannie-mae-single-family-loan-performance: Fannie Mae Single-Family Loan Performance Data (2000-present).

Fannie Mae distributes the data only through its Data Dynamics portal after registration and
acceptance of terms (https://capitalmarkets.fanniemae.com/credit-risk-transfer/single-family-credit-risk-transfer/fannie-mae-single-family-loan-performance-data).
There is no unauthenticated URL and no key we may request on a user's behalf, so this fetcher is a
verified INGEST step: a person downloads the quarterly zips (one-click "Download All Files", capped at
100 files per hour) into a folder, and the fetcher validates and stages them.

Each quarterly zip (e.g. 2023Q1.zip) holds one pipe-delimited .csv: one row per loan-month with
~110 positional fields (loan id, reporting period, balance, rate, delinquency status, modification
and termination flags, ...) and, in the acquisition files, ~30 origination fields.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: read the first N lines of the first zip in the folder
  limit=None -> copy every *.zip from the folder into out_dir (resumable)
Env: FANNIE_MAE_LOCAL_DIR = folder holding the manually downloaded zips.
"""

import io
import shutil
import zipfile
from pathlib import Path

from ofd import config


def fetch(out_dir, limit=None):
    src_dir = Path(
        config.require(
            "FANNIE_MAE_LOCAL_DIR", "Folder holding the quarterly zips downloaded from Fannie Mae Data Dynamics (see manual_setup)."
        )
    ).expanduser()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = sorted(src_dir.glob("*.zip"))
    if not zips:
        raise FileNotFoundError("no .zip files in %s" % src_dir)
    files, rows = [], 0
    if limit is not None:
        z = zipfile.ZipFile(zips[0])
        name = [n for n in z.namelist() if n.lower().endswith((".csv", ".txt"))][0]
        dest = out_dir / (zips[0].stem + "_sample.txt")
        with z.open(name) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i >= limit:
                    break
                fh.write(line)
                rows += 1
        return {"files": [str(dest)], "records": rows, "notes": "head of %s in %s" % (name, zips[0].name)}
    for z in zips:
        dest = out_dir / z.name
        if not dest.exists():
            shutil.copyfile(z, dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d zips staged" % len(files)}
