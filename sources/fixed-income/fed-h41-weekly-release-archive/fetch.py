"""Fetch fed-h41-weekly-release-archive: every weekly Federal Reserve H.4.1 release (HTML), 1997 to present.

H.4.1 "Factors Affecting Reserve Balances of Depository Institutions and Condition Statement of Federal Reserve Banks"
is published each Thursday (Wednesday/Friday around holidays). Each release is a dated archive page with the factors
table, consolidated statement of condition (Treasury, agency debt and MBS holdings, repo, reverse repo, loans),
and statements of condition for each Reserve Bank, plus the SOMA maturity distribution of securities.
Pages: https://www.federalreserve.gov/releases/h41/YYYYMMDD/   (404 for dates with no release)
Also saves the Board's XML data package https://www.federalreserve.gov/releases/h41/data/FRB_h41_xml.zip (9 MB).

fetch(out_dir, limit=None)
  limit=N    -> sample: the N most recent weekly releases (newest first), plus no zip
  limit=None -> all releases from 1997-01-02 (about 1,500 pages), resumable, plus the XML data zip
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov/releases/h41/"
START = dt.date(1997, 1, 2)


def _thursdays(newest_first=True):
    d = dt.date.today()
    d -= dt.timedelta(days=(d.weekday() - 3) % 7)  # most recent Thursday on or before today
    out = []
    while d >= START:
        out.append(d)
        d -= dt.timedelta(days=7)
    return out


def _page(day):
    """Try the Thursday, then Wednesday and Friday (holiday weeks)."""
    for off in (0, -1, 1):
        stamp = (day + dt.timedelta(days=off)).strftime("%Y%m%d")
        try:
            text = http.get_text(BASE + stamp + "/", timeout=60)
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        if "Condition Statement" in text or "Factors Affecting" in text:
            return stamp, text
    return None, None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    days = _thursdays()
    if limit is not None:
        days = days[:limit]
    files, missing = [], 0
    for day in days:
        existing = [out_dir / ("h41_%s.html" % (day + dt.timedelta(days=o)).strftime("%Y%m%d")) for o in (0, -1, 1)]
        have = [p for p in existing if p.exists()]
        if have:
            files.append(str(have[0]))
            continue
        stamp, text = _page(day)
        if not stamp:
            missing += 1
            continue
        dest = out_dir / ("h41_%s.html" % stamp)
        dest.write_text(text, encoding="utf-8")
        files.append(str(dest))
    if limit is None:
        zdest = out_dir / "FRB_h41_xml.zip"
        if not zdest.exists():
            http.download(BASE + "data/FRB_h41_xml.zip", zdest)
        files.append(str(zdest))
    return {"files": files, "records": len(files), "notes": "%d releases fetched, %d weeks without a page" % (len(files), missing)}
