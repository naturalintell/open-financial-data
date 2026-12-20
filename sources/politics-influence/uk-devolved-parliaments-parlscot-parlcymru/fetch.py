"""Fetch uk-devolved-parliaments-parlscot-parlcymru: Scottish Parliament and Welsh Senedd speech corpora (Harvard Dataverse, CC0).

  parlScot v1.1 (doi:10.7910/DVN/EQ9WBE): every spoken contribution in the Scottish Parliament 1999-2021.
      plenary  parlScot_parl_v1.1.csv  (file id 4432885, 578 MB)  columns: date, item, type, name, party, speech ...
      committees parlScot_coms_v1.1.csv (file id 4432889, 970 MB)  adds the committee name
  parlCymru (doi:10.7910/DVN/VILSR8): Welsh Senedd (5th Senedd, 2016-2021) contributions, English and Welsh text
      parlCymru_5th_Senedd.csv (file id 4957018, 201 MB)  columns: date, debate, member_name, party, contribution_en, contribution_cy
Direct file URL: https://dataverse.harvard.edu/api/access/datafile/{id}

Output: raw/<file>.csv as published; the harness counts rows.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first ~N*2 KB of each file (partial last row is discarded when counting), minimum 2 MB
  limit=None -> the three full CSV files (1.75 GB), resumable via http.download
"""

import csv
from pathlib import Path

from ofd import http

FILES = [
    ("parlScot_parl_v1.1.csv", 4432885, "speech"),
    ("parlScot_coms_v1.1.csv", 4432889, "speech"),
    ("parlCymru_5th_Senedd.csv", 4957018, "contribution_en"),
]
URL = "https://dataverse.harvard.edu/api/access/datafile/%d"


def _count(path, col):
    csv.field_size_limit(10**9)
    n = chars = 0
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        rd = csv.DictReader(fh)
        try:
            for row in rd:
                t = row.get(col)
                if t and t != "NA":
                    n += 1
                    chars += len(t)
        except csv.Error:
            pass
    return n, chars


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, total, chars = [], 0, 0
    for name, fid, col in FILES:
        dest = out_dir / "raw" / name
        if limit is None:
            http.download(URL % fid, dest, timeout=900)
        else:
            http.download(URL % fid, dest, max_bytes=max(2_000_000, limit * 2000), resume=False)
        n, c = _count(dest, col)
        files.append(str(dest))
        total += n
        chars += c
    return {"files": files, "records": total, "notes": "%d contributions, %.1f M characters of text" % (total, chars / 1e6)}
