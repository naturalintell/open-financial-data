"""Fetch fed-reg-ii-debit-interchange: Federal Reserve Regulation II (debit card interchange) reports and data.

Every other year the Board surveys debit and prepaid card issuers and payment card networks (Regulation II, the Durbin
Amendment): transaction counts and values, interchange fees, network fees, fraud losses and prevention costs, by issuer
type (exempt and covered, prepaid, signature and PIN). Published as a Reports and Data workbook (regiireportsdata.xls),
the biennial "Debit Card Interchange Fee and Routing" report PDFs and the survey instruments. This fetcher reads the
index page and downloads every linked xls and pdf under /paymentsystems/files/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the workbook plus the N-1 newest PDFs
  limit=None -> every linked file (about 35 files, 15-25 MB)
"""

import re
from pathlib import Path

from ofd import http

HOST = "https://www.federalreserve.gov"
PAGE = HOST + "/paymentsystems/regii-data-collections.htm"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    hrefs = re.findall(r'href="((?:https://www\.federalreserve\.gov)?/paymentsystems/files/[^"]+\.(?:xls|xlsx|pdf))"', html)
    seen, urls = set(), []
    for h in hrefs:
        u = h if h.startswith("http") else HOST + h
        if u not in seen:
            seen.add(u)
            urls.append(u)
    if not urls:
        raise http.FetchError("no files linked on the Regulation II data page", 200, PAGE)
    # data workbook first, then reports newest first (names carry the year)
    urls.sort(key=lambda u: (not u.endswith((".xls", ".xlsx")), -int((re.findall(r"(20\d\d)", u) or ["0"])[0])))
    if limit:
        urls = urls[:limit]
    files = []
    for u in urls:
        dest = out_dir / u.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(u, dest, max_bytes=30_000_000)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d files from %s" % (len(files), PAGE)}
