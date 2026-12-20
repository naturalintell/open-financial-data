"""Fetch sec-form-d-data-sets: SEC's quarterly structured extracts of every Form D / D-A notice.

Each quarter is one zip of tab-separated tables (FORMDSUBMISSION, ISSUERS, OFFERING,
RECIPIENTS, RELATEDPERSONS, SIGNATURES). 2008 Q1 to present.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest available quarter only, first N rows of each table,
                read through HTTP Range requests (the zip is not downloaded)
  limit=None -> every quarterly zip, saved as-is (resumable)

Needs OFD_CONTACT in .env: sec.gov rejects clients without a contact email.
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar

URL = "https://www.sec.gov/files/structureddata/data/form-d-data-sets/%dq%d_d.zip"
FIRST = (2008, 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, quarters = [], 0, 0
    for y, q in edgar.quarters_newest_first(FIRST):
        url = URL % (y, q)
        try:
            if limit is None:
                dest = out_dir / ("%dq%d_d.zip" % (y, q))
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
        got, count = edgar.sample_zip_tables(z, out_dir / ("%dq%d" % (y, q)), limit, (".tsv",))
        files += got
        rows += count
        quarters += 1
        break  # sample mode: one quarter is enough
    return {"files": files[:20], "records": rows, "notes": "%d quarter(s)" % quarters}
