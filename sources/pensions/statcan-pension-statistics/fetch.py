"""Fetch statcan-pension-statistics: Statistics Canada tables on pension plans, pension funds, CPP and QPP.

Discovery: https://www150.statcan.gc.ca/t1/wds/rest/getAllCubesListLite lists every table (product id + title).
Every table whose English title contains "pension" (registered pension plans, trusteed pension funds, CPP/QPP
balance sheets, government pension plans, pension funds in the financial accounts...) is downloaded as the
full-table CSV zip  https://www150.statcan.gc.ca/n1/tbl/csv/{productId}-eng.zip  (data CSV + metadata CSV).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recently updated matching tables, zips downloaded as-is
  limit=None -> every matching table (resumable: existing zips skipped)
"""

import json
from pathlib import Path

from ofd import http

CATALOGUE = "https://www150.statcan.gc.ca/t1/wds/rest/getAllCubesListLite"
CSV_ZIP = "https://www150.statcan.gc.ca/n1/tbl/csv/%s-eng.zip"
KEYWORD = "pension"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cubes = [c for c in http.get_json(CATALOGUE, timeout=180) if KEYWORD in c.get("cubeTitleEn", "").lower()]
    cubes.sort(key=lambda c: c.get("releaseTime") or c.get("cubeEndDate") or "", reverse=True)
    (out_dir / "catalogue.json").write_text(json.dumps(cubes, ensure_ascii=False, indent=1), encoding="utf-8")
    files = [str(out_dir / "catalogue.json")]
    n = 0
    for c in cubes:
        if limit is not None and n >= limit:
            break
        pid = str(c["productId"])
        dest = out_dir / ("%s-eng.zip" % pid)
        if not dest.exists():
            try:
                http.download(CSV_ZIP % pid, dest, timeout=300)
            except http.FetchError as e:
                if e.status == 404:  # archived tables have no CSV download
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d tables of %d matching" % (n, len(cubes))}
