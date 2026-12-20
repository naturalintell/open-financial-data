"""Fetch fhfa-nmdb-aggregate-statistics: FHFA National Mortgage Database (NMDB) aggregate statistics.

The NMDB is a 5 percent random sample of US first-lien mortgages built from credit-bureau files. FHFA publishes aggregate
statistics by geography (US, rural/non-rural, census region and division, state, 100 metros) and submarket (home purchase,
refinance, Enterprise, FHA/VA, other): new mortgages (counts, amounts, credit score, LTV, DTI, rate), outstanding mortgages,
and performance (30-60 and 90+ days past due, foreclosure, forbearance), quarterly from 2002 and monthly for national series.
Every table is a zipped CSV on one page, plus the data dictionary and technical documentation PDFs.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest files on the page
  limit=None -> every zip and PDF linked on https://www.fhfa.gov/data/nmdb (about 215 MB)
"""

import re
from pathlib import Path

from ofd import http

HOST = "https://www.fhfa.gov"
PAGE = HOST + "/data/nmdb"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    hrefs = sorted(set(re.findall(r'href="(/document/d/nmdb/[^"]+\.(?:zip|pdf))"', html)))
    if not hrefs:
        raise http.FetchError("no NMDB files linked on the page", 200, PAGE)
    sized = [(http.content_length(HOST + h) or 0, h) for h in hrefs]
    sized.sort()
    if limit:
        sized = [x for x in sized if "performance" in x[1] or x[1].endswith(".pdf")][:limit]
    files = []
    for size, h in sized:
        dest = out_dir / h.rsplit("/", 1)[-1]
        if not (dest.exists() and dest.stat().st_size == size):
            http.download(HOST + h, dest, timeout=900)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "%d files (%.0f MB) from %s" % (len(files), sum(s for s, _ in sized) / 1e6, PAGE),
    }
