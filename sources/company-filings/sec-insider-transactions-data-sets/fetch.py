"""Fetch sec-insider-transactions-data-sets: DERA Insider Transactions Data Sets (Forms 3, 4, 5 as flat tables).

One zip per quarter, 2006 Q1 to present: {yyyy}q{q}_form345.zip. Tables (tab-delimited): SUBMISSION, REPORTINGOWNER,
NONDERIV_TRANS, NONDERIV_HOLDING, DERIV_TRANS, DERIV_HOLDING, FOOTNOTES, OWNER_SIGNATURE. The newest quarters moved
from /files/structureddata/ to /files/datastandardsinnovation/, so both locations are tried.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest published quarter, first N rows of each table, via HTTP Range
  limit=None -> every quarterly zip, saved as-is (resumable)
"""

from pathlib import Path

from ofd import http
from ofd.kit import edgar

BASES = [
    "https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/",
    "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/",
]
FIRST = (2006, 1)


def _open(fname, sample):
    last = None
    for base in BASES:
        url = base + fname
        try:
            return url, (http.open_remote_zip(url) if sample else None)
        except http.FetchError as e:
            if e.status in (403, 404):
                last = e
                continue
            raise
    raise last


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, quarters = [], 0, 0
    for y, q in edgar.quarters_newest_first(FIRST):
        fname = "%dq%d_form345.zip" % (y, q)
        try:
            if limit is None:
                dest = out_dir / fname
                if not dest.exists():
                    last = None
                    for base in BASES:
                        try:
                            http.download(base + fname, dest)
                            break
                        except http.FetchError as e:
                            last = e
                            if e.status not in (403, 404):
                                raise
                    else:
                        raise last
                files.append(str(dest))
                quarters += 1
                continue
            _, z = _open(fname, True)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        got, count = edgar.sample_zip_tables(z, out_dir / ("%dq%d" % (y, q)), limit, (".tsv", ".txt"))
        files += got
        rows += count
        quarters += 1
        break
    return {"files": files[:20], "records": rows, "notes": "%d quarter(s)" % quarters}
