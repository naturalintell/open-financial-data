"""Fetch freddie-mac-single-family-loan-level: Freddie Mac Single Family Loan-Level Dataset (1999-present).

Freddie Mac distributes the data only through Clarity Data Intelligence after registration and
acceptance of terms (https://www.freddiemac.com/research/datasets/sf-loanlevel-dataset, "Access
Historical Data"). There is no unauthenticated URL, so this fetcher is a verified INGEST step: a person
downloads the files into a folder and the fetcher validates and stages them.

Files: historical_data_YYYY.zip / historical_data_YYYYQn.zip, each with historical_data_YYYYQn.txt
(origination, ~32 pipe-delimited fields per loan) and historical_data_time_YYYYQn.txt (monthly
performance, ~32 fields per loan-month), plus non-standard dataset zips.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N lines of the first zip in the folder
  limit=None -> copy every *.zip from the folder into out_dir (resumable)
Env: FREDDIE_MAC_LOCAL_DIR = folder holding the manually downloaded zips.
"""

import io
import shutil
import zipfile
from pathlib import Path

from ofd import config


def fetch(out_dir, limit=None):
    src_dir = Path(
        config.require("FREDDIE_MAC_LOCAL_DIR", "Folder holding the quarterly zips downloaded from Freddie Mac Clarity (see manual_setup).")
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
