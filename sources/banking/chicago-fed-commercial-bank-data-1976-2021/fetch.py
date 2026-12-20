"""Fetch chicago-fed-commercial-bank-data-1976-2021: Federal Reserve Bank of Chicago quarterly commercial-bank
Report of Condition and Income (Call Report) datasets, 1976Q1 onward, one SAS XPORT (.xpt) file per quarter,
zipped. Individual-bank financial data (about 2,400-4,200 variables per bank) for all banks regulated by the
Fed, FDIC and OCC. The Chicago Fed stopped adding periods after 2021Q2 (later data: FFIEC CDR).

Three pages list the zips: 1976-2000, 2001-2010, and the 2011-2014 structure-era files. Plus documentation:
notes on forming consistent time series, regulatory capital notes, CDR import helper.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~1 MB of the XPORT member of N quarterly zips (HTTP Range through
                http.open_remote_zip), spread over the eras, plus the documentation files
  limit=None -> every zip saved as-is (about 2.3 GB for 147 files, resumable: existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.chicagofed.org"
PAGES = [
    "commercial-bank-data-complete-1976-2000",
    "commercial-bank-data-complete-2001-2010",
    "commercial-bank-structure-data",
    "commercial-bank-data",
]
LINK = re.compile(r'href="(/-/media/[^"]+\.(?:zip|pdf|txt|sas))"')


def _links():
    zips, docs = set(), set()
    for p in PAGES:
        html = http.get_text(BASE + "/banking/financial-institution-reports/" + p)
        for u in LINK.findall(html):
            (zips if u.endswith(".zip") else docs).add(u)
    return sorted(zips, key=lambda u: _key(u)), sorted(docs)


def _key(u):
    m = re.search(r"call(\d\d)(\d\d)", u)
    yy, mm = int(m.group(1)), int(m.group(2))
    return ((2000 + yy) if yy < 50 else (1900 + yy)) * 100 + mm


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips, docs = _links()
    files = []
    for u in docs:
        dest = out_dir / "docs" / Path(u).name
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            dest.write_bytes(http.get(BASE + u).content)
        files.append(str(dest))
    if limit is None:
        chosen = zips
    else:  # evenly spread over 1976-2014 so the sample covers both layouts
        step = max(1, len(zips) // int(limit))
        chosen = zips[::step][: int(limit)]
    n = 0
    for u in chosen:
        name = Path(u).name
        if limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(BASE + u, dest)
        else:
            z = http.open_remote_zip(BASE + u)
            member = z.infolist()[0]
            dest = out_dir / (Path(member.filename).stem + ".head.xpt")
            with z.open(member) as fh:
                dest.write_bytes(fh.read(1_000_000))
        files.append(str(dest))
        n += 1
    return {
        "files": files,
        "records": n,
        "notes": "%d quarterly files (%s)" % (n, "full zips" if limit is None else "first 1 MB of XPORT member each"),
    }
