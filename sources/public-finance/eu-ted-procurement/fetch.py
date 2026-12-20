"""Fetch eu-ted-procurement: Tenders Electronic Daily (EU public procurement notices), daily XML packages.

TED publishes every notice (contract notices, award notices, prior information notices, in
TED-XML up to 2023 and eForms UBL XML since) as one tar.gz per publication day:
  https://ted.europa.eu/packages/daily/<YYYY><NNNNN>    (NNNNN = running issue number in the year)
Keyless, about 10-30 MB per package, roughly 250 packages a year, available from 2011.
The search API (POST https://api.ted.europa.eu/v3/notices/search) is keyless too and gives totals
and per-notice fields; the packages are the efficient route for bulk.

  limit=N    -> sample mode: the N most recent daily packages, downloaded whole
  limit=None -> every package from START_YEAR to today, newest first, resumable (existing skipped)
"""

import tarfile
from pathlib import Path

from ofd import http

URL = "https://ted.europa.eu/packages/daily/%04d%05d"
START_YEAR = 2011
MAX_ISSUE = 400


def _exists(year, n):
    try:
        http.head(URL % (year, n))
        return True
    except http.FetchError as e:
        if e.status in (404, 400):
            return False
        raise


def _last_issue(year):
    """Highest issue number published in `year` (binary search; issues are consecutive)."""
    if not _exists(year, 1):
        return 0
    lo, hi = 1, MAX_ISSUE
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _exists(year, mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


def fetch(out_dir, limit=None):
    import datetime as dt

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    year = dt.date.today().year
    while year >= START_YEAR and (limit is None or len(files) < limit):
        last = _last_issue(year)
        n = last
        while n >= 1 and (limit is None or len(files) < limit):
            dest = out_dir / str(year) / ("%04d%05d.tar.gz" % (year, n))
            if not dest.exists():
                try:
                    info = http.download(URL % (year, n), dest, retries=2, resume=False)
                    nbytes += info["bytes"]
                except http.FetchError as e:
                    if e.status != 404:  # a missing issue number is skipped, not fatal
                        raise
                    n -= 1
                    continue
            files.append(str(dest))
            n -= 1
        year -= 1
    records = 0
    packages = list(files)
    for f in packages if limit is not None else []:  # sample mode: count notices and keep a few as plain XML
        with tarfile.open(f) as tar:
            for m in tar:
                if m.isfile() and m.name.endswith(".xml"):
                    records += 1
                    if records <= 60:
                        x = out_dir / "notices" / Path(m.name).name
                        x.parent.mkdir(exist_ok=True)
                        x.write_bytes(tar.extractfile(m).read())
                        files.append(str(x))
    return {
        "files": files,
        "records": records,
        "notes": "%d daily packages, %d bytes downloaded this run (notice XML inside each tar.gz)" % (len(packages), nbytes),
    }
