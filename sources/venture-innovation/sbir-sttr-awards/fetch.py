"""Fetch sbir-sttr-awards: every SBIR/STTR award since 1983 as one CSV, abstracts included.

SBIR.gov publishes the whole awards table as a static file (all agencies, ~300k awards).
The JSON API at api.www.sbir.gov answers 403 to scripted clients, so the bulk file is the route.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first ~N awards (the first N*4 KB of the file, cut at a row boundary)
  limit=None -> the whole file, saved as-is (about 370 MB; resumable download)
"""

import csv
import io
from pathlib import Path

from ofd import http

URL = "https://data.www.sbir.gov/awarddatapublic/award_data.csv"
URL_NO_ABSTRACT = "https://data.www.sbir.gov/mod_awarddatapublic_no_abstract/award_data_no_abstract.csv"


def _count_rows(path):
    csv.field_size_limit(10_000_000)
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        return sum(1 for _ in csv.reader(fh)) - 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "award_data.csv"
    if limit is None:
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": _count_rows(dest), "notes": "full awards CSV"}
    r = http.get(URL, max_bytes=max(20000, limit * 4096))
    text = r.content.decode("utf-8", errors="replace")
    # drop the (probably) half-cut last record: keep up to the last line that ends a CSV row
    rows = []
    csv.field_size_limit(10_000_000)
    rd = csv.reader(io.StringIO(text))
    try:
        for row in rd:
            rows.append(row)
    except csv.Error:
        pass
    rows = rows[: limit + 1]  # header + limit awards (the final partial row is dropped below)
    if r.truncated and len(rows) > 1 and len(rows) <= limit:
        rows = rows[:-1]
    with open(dest, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, quoting=csv.QUOTE_MINIMAL).writerows(rows)
    return {"files": [str(dest)], "records": len(rows) - 1, "notes": "sample of first awards; full file is %s" % URL}
