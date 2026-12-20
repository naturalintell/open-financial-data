"""Fetch retraction-watch-database: the Retraction Watch database of retracted papers, as published by Crossref (CC0).

One CSV (about 69 MB, about 60,000+ rows) at the Crossref GitLab repository; one row per retraction notice with
title, subject (BLS/BUS/SOC...), journal, publisher, authors, original and retraction DOIs, nature and reasons.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows (a byte-limited ranged download cut at a row boundary)
  limit=None -> the whole file
"""

import csv
import io
from pathlib import Path

from ofd import http

URL = "https://gitlab.com/crossref/retraction-watch-data/-/raw/main/retraction_watch.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "retraction_watch.csv"
    if limit is None:
        if not dest.exists():
            http.download(URL, dest)
    else:
        # rows average about 1.2 KB; a generous byte cap, then trim to whole CSV rows
        r = http.get(URL, max_bytes=max(50_000, limit * 3000))
        text = r.content.decode("utf-8", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
        keep = rows[: limit + 1]
        with open(dest, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(keep)
    with open(dest, newline="", encoding="utf-8", errors="replace") as fh:
        n = sum(1 for _ in csv.reader(fh)) - 1
    return {"files": [str(dest)], "records": n, "notes": "%d rows" % n}
