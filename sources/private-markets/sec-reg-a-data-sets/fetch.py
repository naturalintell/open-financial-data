"""Fetch sec-reg-a-data-sets: SEC Regulation A data sets, quarterly flattened tables from Forms 1-A, 1-K and 1-Z.

Index page lists one zip per quarter back to 2015 Q2; the folder differs by period
(.../structureddata/data/regulation-data-sets/ vs .../datastandardsinnovation/data/regulation-data-sets/
vs regulation-a-data-sets), so the real links are read from the page. Table layouts: https://www.sec.gov/files/RegA.pdf

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest quarter only, first N rows of each table, read via HTTP Range (no full download)
  limit=None -> every quarterly zip, saved as-is (resumable)

Needs OFD_CONTACT in .env (sec.gov requires a contact email in the User-Agent).
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar


INDEX = "https://www.sec.gov/data-research/sec-markets-data/regulation-data-sets"
PATTERN = r"\d{4}q[1-4]_rega\.zip$"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = edgar.page_links(INDEX, PATTERN)
    files, rows = [], 0
    if limit is None:
        for u in urls:
            files.append(str(edgar.save_download(u, out_dir)))
        return {"files": files, "records": len(files), "notes": "%d quarterly zips" % len(files)}
    for u in urls[:1]:
        z = http.open_remote_zip(u)
        qdir = out_dir / u.rsplit("/", 1)[-1].replace(".zip", "")
        qdir.mkdir(parents=True, exist_ok=True)
        got, count = edgar.sample_zip_tables(z, qdir, limit)
        files += got
        rows += count
    return {"files": files, "records": rows, "notes": "newest quarter only: %s" % (urls[0] if urls else "no links found")}
