"""Fetch cdfi-fund-tlr-clr-public-data: US Treasury CDFI Fund public data releases.

Community Development Financial Institutions (CDFIs) report every loan and investment they make to the CDFI Fund
(Transaction Level Report, TLR: about 1M transactions per year with amount, rate, term, purpose, borrower type, census
tract) and consumer lending by tract (Consumer Loan Report, CLR). Masked public files are released annually as
"Data, Documentation, and Instructions" zips, with a performance snapshot PDF per year. The New Markets Tax Credit (NMTC)
programme publishes a cumulative data file (Excel) and summary report each year. All are linked from one page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest files linked on the page
  limit=None -> all ~28 linked files (about 96 MB)
"""

import re
from pathlib import Path

from ofd import http

HOST = "https://www.cdfifund.gov"
PAGE = HOST + "/documents/data-releases"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    # the page uses unquoted attributes: <a href=/system/files/... target=_blank>Title</a>
    items = re.findall(r'views-field-name"><span class=field-content><a href=(/system/files/[^\s>]+)[^>]*>([^<]+)</a>', html)
    if not items:
        raise http.FetchError("no data-release links found", 200, PAGE)
    sized = sorted((http.content_length(HOST + h) or 0, h, t) for h, t in items)
    if limit:
        sized = sized[:limit]
    files = []
    for size, h, title in sized:
        dest = out_dir / h.rsplit("/", 1)[-1]
        if not (dest.exists() and dest.stat().st_size == size):
            http.download(HOST + h, dest, timeout=600)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "%d files (%.1f MB) of %d on the page" % (len(files), sum(s for s, _, _ in sized) / 1e6, len(items)),
    }
