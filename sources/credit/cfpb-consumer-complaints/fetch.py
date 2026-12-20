"""Fetch cfpb-consumer-complaints: the CFPB Consumer Complaint Database (2011-present, ~19.8M rows).

Official nightly export: files.consumerfinance.gov/ccdb/complaints.csv.zip (one 6 GB CSV inside a
378 MB zip). Columns: date received, product, sub-product, issue, sub-issue, company, state, ZIP,
tags, channel, company response, timely flag, complaint id (consumer narratives are no longer in
the export). The same data is also queryable at /data-research/consumer-complaints/search/api/v1/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N CSV rows, read through HTTP Range (zip not downloaded)
  limit=None -> the full zip, saved as-is (resumable)
"""

import io
from pathlib import Path

from ofd import http

URL = "https://files.consumerfinance.gov/ccdb/complaints.csv.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "complaints.csv.zip"
        if not dest.exists():
            http.download(URL, dest, timeout=600)
        return {"files": [str(dest)], "records": 0, "notes": "full zip; unzip gives complaints.csv"}
    z = http.open_remote_zip(URL)
    name = z.namelist()[0]
    dest = out_dir / "complaints_sample.csv"
    rows = 0
    with z.open(name) as src, open(dest, "w", encoding="utf-8", newline="") as fh:
        for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace", newline="")):
            if i > limit:
                break
            fh.write(line)
            rows += 1
    return {"files": [str(dest)], "records": max(rows - 1, 0), "notes": "first rows of %s" % name}
