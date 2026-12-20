"""Fetch ecb-speeches-dataset: every ECB speech, interview and blog-style statement as one pipe-separated file.

The ECB publishes a single CSV (all_ECB_speeches.csv, '|' delimited: date|speakers|title|subtitle|contents)
that is regenerated whenever a new speech goes up. Sample mode reads the first ~limit*12 KB with a Range
request and keeps only complete rows; full mode downloads the whole file (~60 MB).

fetch(out_dir, limit=None)
  limit=N    -> first N speeches (the file is newest-first)
  limit=None -> the entire file
"""

import csv
import io
from pathlib import Path

from ofd import http

URL = "https://www.ecb.europa.eu/press/key/shared/data/all_ECB_speeches.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "all_ECB_speeches.csv"
    csv.field_size_limit(10**9)
    if limit is None:
        http.download(URL, dest)
        with open(dest, newline="", encoding="utf-8-sig") as fh:
            n = sum(1 for _ in csv.reader(fh, delimiter="|", quoting=csv.QUOTE_NONE)) - 1
        return {"files": [str(dest)], "records": n, "notes": "full file"}
    resp = http.get(URL, max_bytes=max(200_000, limit * 30_000))
    text = resp.content.decode("utf-8-sig", errors="ignore")
    if resp.truncated:
        text = text[: text.rfind("\n") + 1]  # drop the cut-off last row
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter="|", quoting=csv.QUOTE_NONE))
    header, body = rows[0], rows[1 : limit + 1]
    with open(dest, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="|", quoting=csv.QUOTE_NONE, escapechar="\\", lineterminator="\n")
        w.writerow(header)
        w.writerows(body)
    return {"files": [str(dest)], "records": len(body), "notes": "sample of newest speeches; header=%s" % "|".join(header)}
