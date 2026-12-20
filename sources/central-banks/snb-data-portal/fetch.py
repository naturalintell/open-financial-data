"""Fetch snb-data-portal: all data cubes of the Swiss National Bank data portal (data.snb.ch).

The portal's sitemap (https://data.snb.ch/sitemap) lists ~240 cube pages (/en/topics/<topic>/cube/<cubeId>).
Each cube downloads as semicolon CSV from https://data.snb.ch/api/cube/<cubeId>/data/csv/en, and its dimension
labels as JSON from /api/cube/<cubeId>/dimensions/en. Both are saved (cubes/<id>.csv, dims/<id>.json).

fetch(out_dir, limit=None)
  limit=N    -> first N cubes in sitemap order
  limit=None -> all cubes (about 240 + 240 requests); resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://data.snb.ch"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("cubes", "dims"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    xml = http.get_text(BASE + "/sitemap")
    ids = list(dict.fromkeys(re.findall(r"<loc>https://data\.snb\.ch/en/topics/[^/<]+/cube/([A-Za-z0-9_\-]+)</loc>", xml)))
    if limit:
        ids = ids[:limit]
    files, lines, skipped = [], 0, 0
    for cid in ids:
        csv_path = out_dir / "cubes" / (cid + ".csv")
        dim_path = out_dir / "dims" / (cid + ".json")
        try:
            if not csv_path.exists():
                http.download(BASE + "/api/cube/%s/data/csv/en" % cid, csv_path)
            if not dim_path.exists():
                http.download(BASE + "/api/cube/%s/dimensions/en" % cid, dim_path)
        except http.FetchError:
            skipped += 1
            continue
        files += [str(csv_path), str(dim_path)]
        with open(csv_path, "rb") as fh:
            lines += sum(1 for _ in fh)
    return {"files": files, "records": lines, "notes": "%d cubes (records = CSV lines), %d skipped" % (len(ids) - skipped, skipped)}
