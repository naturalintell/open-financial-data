"""Fetch sec-financial-statement-data-sets: DERA Financial Statement Data Sets (numeric XBRL face financials).

One zip per quarter, 2009 Q1 to present: sub.txt (submissions), num.txt (numeric facts), tag.txt, pre.txt
(presentation), plus readme. Tab-delimited.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest published quarter, first N rows of each table, via HTTP Range
  limit=None -> every quarterly zip, saved as-is (resumable)
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar

URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/%dq%d.zip"
FIRST = (2009, 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, quarters = [], 0, 0
    for y, q in edgar.quarters_newest_first(FIRST):
        url = URL % (y, q)
        try:
            if limit is None:
                dest = out_dir / ("%dq%d.zip" % (y, q))
                if not dest.exists():
                    http.download(url, dest)
                files.append(str(dest))
                quarters += 1
                continue
            z = http.open_remote_zip(url)
        except http.FetchError as e:
            if e.status in (403, 404):  # quarter not published yet
                continue
            raise
        got, count = edgar.sample_zip_tables(z, out_dir / ("%dq%d" % (y, q)), limit, ".txt")
        files += got
        rows += count
        quarters += 1
        break
    return {"files": files[:20], "records": rows, "notes": "%d quarter(s)" % quarters}
