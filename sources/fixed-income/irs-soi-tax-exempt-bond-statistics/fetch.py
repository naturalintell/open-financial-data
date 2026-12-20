"""Fetch irs-soi-tax-exempt-bond-statistics: IRS Statistics of Income tables on tax-exempt bonds (Form 8038 series).

Page: https://www.irs.gov/statistics/soi-tax-stats-tax-exempt-bond-statistics
It links about 230 annual files under /pub/irs-soi/ (Excel tables, 1995-present, plus the PDF articles from the SOI
Bulletin): new tax-exempt governmental bond issues and private activity bonds by purpose, issuer type, state, term,
issue price, and bond-financed facilities, compiled from Forms 8038, 8038-G, 8038-GC, 8038-CP.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N files from the page (keeps the page order, newest year groups first or last as listed)
  limit=None -> every linked .xls/.xlsx/.pdf (about 230 files, about 10 MB), existing files skipped
"""

import re
from pathlib import Path

from ofd import http

HOST = "https://www.irs.gov"
PAGE = HOST + "/statistics/soi-tax-stats-tax-exempt-bond-statistics"
LINK = re.compile(r'href="(/pub/(?:irs-soi|irs-pdf)/[A-Za-z0-9_\-\.]+\.(?:xls|xlsx|pdf))"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE, timeout=60)
    paths = []
    for p in LINK.findall(html):
        if p not in paths:
            paths.append(p)
    if not paths:
        raise RuntimeError("no data links found on the IRS tax-exempt bond page; layout changed?")

    def year(path):  # file names start with a two-digit year: 86..99 are 1900s, 00..30 are 2000s
        m = re.match(r"(\d\d)", path.rsplit("/", 1)[-1])
        return (1900 + int(m.group(1)) if int(m.group(1)) >= 50 else 2000 + int(m.group(1))) if m else 0

    paths.sort(key=year, reverse=True)  # newest first
    if limit is not None:
        paths = paths[:limit]
    files = []
    for p in paths:
        dest = out_dir / p.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(HOST + p, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d files" % len(files)}
