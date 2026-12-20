"""Fetch uk-companies-house-accounts: Companies House "Free Accounts Data Product".

download.companieshouse.gov.uk/en_accountsdata.html lists daily zips (Accounts_Bulk_Data-YYYY-MM-DD.zip,
~90-140 MB each, ~15,000 iXBRL/XBRL account files per file); en_monthlyaccountsdata.html lists the
previous month's file during the first days of each month. Only a rolling window stays online
(7 days from 8 Dec 2026), so the full run must be scheduled daily.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N account files streamed out of the newest daily zip by HTTP Range
  limit=None -> every zip currently listed on the daily and monthly pages (resumable, skips existing)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://download.companieshouse.gov.uk/"
PAGES = ["en_accountsdata.html", "en_monthlyaccountsdata.html"]


def _zips():
    names = []
    for p in PAGES:
        try:
            html = http.get_text(BASE + p)
        except http.FetchError:
            continue
        names += re.findall(r'href="([^"/]*Accounts_[A-Za-z_]*Data-[^"/]*\.zip)"', html)
    names = sorted(set(names), reverse=True)
    if not names:
        raise http.FetchError("no accounts zips listed on %s" % PAGES)
    return names


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = _zips()
    files = []
    if limit is None:
        for name in zips:
            dest = out_dir / name
            if not dest.exists():
                http.download(BASE + name, dest)
            files.append(str(dest))
        return {"files": files[:20], "records": None, "notes": "%d zip files (each ~15,000 account files)" % len(zips)}
    z = http.open_remote_zip(BASE + zips[0])
    infos = [i for i in z.infolist() if i.filename.lower().endswith((".html", ".xml"))]
    n = 0
    for info in infos[:limit]:
        dest = out_dir / info.filename
        dest.write_bytes(z.read(info))
        files.append(str(dest))
        n += 1
    return {
        "files": files,
        "records": n,
        "notes": "first %d account files of %s (%d members, %d zips listed)" % (n, zips[0], len(z.namelist()), len(zips)),
    }
