"""Fetch census-lehd-pseo: LEHD Post-Secondary Employment Outcomes (PSEO), earnings and industry of graduates by institution, degree and field.

https://lehd.ces.census.gov/data/pseo/latest_release/all/ : pseoe_all.csv.gz (earnings), pseof_all.csv.gz (flows to industry/state), pseo_all_institutions.csv,
pseo_all_partners.txt, version_pseo.txt. The per-state folders are subsets of `all`, so only `all` is fetched.
The code lists that label the data (degree level, CIP field, industry, geography, institution level, aggregation level,
status flags) come from https://lehd.ces.census.gov/data/schema/latest/ and are saved under labels/.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N rows of pseoe_all.csv.gz (Range read of the gzip head) plus the institution list and version file
  limit=None -> the five files in `all/`, resumable (about 200 MB gzip, 3.4 GB csv)
"""

import zlib
from pathlib import Path

from ofd import http

BASE = "https://lehd.ces.census.gov/data/pseo/latest_release/all/"
FILES = ["version_pseo.txt", "pseo_all_institutions.csv", "pseo_all_partners.txt", "pseoe_all.csv.gz", "pseof_all.csv.gz"]
SCHEMA = "https://lehd.ces.census.gov/data/schema/latest/"
LABELS = ["label_degree_level.csv", "label_cipcode.csv", "label_industry.csv", "label_geography.csv", "label_inst_level.csv", "label_agg_level_pseo.csv", "label_flags.csv"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        raw = http.get(BASE + "pseoe_all.csv.gz", max_bytes=400_000).content
        text = zlib.decompressobj(31).decompress(raw).decode("utf-8", errors="replace")
        lines = text.split("\n")[: limit + 1]
        dest = out_dir / "pseoe_all_head.csv"
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rows = len(lines) - 1
        files.append(str(dest))
        for name in ("version_pseo.txt", "pseo_all_institutions.csv"):
            d = out_dir / name
            http.download(BASE + name, d)
            files.append(str(d))
        return {"files": files, "records": rows, "notes": "head of pseoe_all.csv.gz plus institutions and version"}
    for name in FILES:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest)
        files.append(str(dest))
    (out_dir / "labels").mkdir(exist_ok=True)
    for name in LABELS:
        dest = out_dir / "labels" / name
        http.download(SCHEMA + name, dest)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "gunzip the two csv.gz files; version_pseo.txt lists the state vintages"}
