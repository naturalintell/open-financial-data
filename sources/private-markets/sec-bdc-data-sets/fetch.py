"""Fetch sec-bdc-data-sets: SEC Business Development Company (BDC) Data Sets, flat files extracted from the
XBRL financial statements and schedules of investments filed by BDCs (10-K, 10-Q, N-CSR style reports), Oct 2022 onward.

File names: {yyyy}q{n}_bdc.zip (2022-2025 quarterly) and {yyyy}_{mm}_bdc.zip (2026 onward monthly), in folders under
https://www.sec.gov/files/datastandardsinnovation/data/... The index page is read for the real links.
Table definitions: https://www.sec.gov/files/bdc_readme.pdf

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the smallest-effort case, newest zip only, first N rows of each table via HTTP Range
  limit=None -> every zip on the page, saved as-is (resumable)

Needs OFD_CONTACT in .env (sec.gov requires a contact email in the User-Agent).
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar


INDEX = "https://www.sec.gov/data-research/sec-markets-data/bdc-data-sets"
PATTERN = r"\d{4}(q[1-4]|_\d{2})_bdc\.zip$"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = edgar.page_links(INDEX, PATTERN)
    files, rows = [], 0
    if limit is None:
        for u in urls:
            files.append(str(edgar.save_download(u, out_dir)))
        return {"files": files, "records": len(files), "notes": "%d zips" % len(files)}
    for u in urls[:1]:
        z = http.open_remote_zip(u)
        qdir = out_dir / u.rsplit("/", 1)[-1].replace(".zip", "")
        qdir.mkdir(parents=True, exist_ok=True)
        got, count = edgar.sample_zip_tables(z, qdir, limit)
        files += got
        rows += count
    return {"files": files, "records": rows, "notes": "newest zip only: %s" % (urls[0] if urls else "no links found")}
