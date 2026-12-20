"""Fetch boe-credit-conditions-survey: Bank of England Credit Conditions Survey (CCS), quarterly 2007 Q4 onward.

Lenders (banks, building societies, non-banks) report changes in the availability of credit and demand for secured
lending, unsecured lending, credit cards and corporate lending. Each edition has an HTML page
(/credit-conditions-survey/<year>/<year>-q<n>) with the narrative and charts, plus the full report PDF (older editions)
and/or the annex workbook with the underlying balance-of-lenders data (newer editions). The three questionnaires
(workbooks) are linked from every page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N editions (page + linked pdf/xlsx)
  limit=None -> every edition 2007 Q4 to now, with all linked pdf/xls/xlsx (resumable)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

BASE = "https://www.bankofengland.co.uk"
FILE = re.compile(r'href="(/-/media/boe/files/credit-conditions-survey/[^"]+\.(?:pdf|xlsx?|csv))"', re.I)


def _editions():
    today = dt.date.today()
    y, q = today.year, (today.month - 1) // 3 + 1
    while (y, q) >= (2007, 4):
        yield y, q
        q -= 1
        if q == 0:
            y, q = y - 1, 4


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for y, q in _editions():
        url = "%s/credit-conditions-survey/%d/%d-q%d" % (BASE, y, y, q)
        try:
            html = http.get_text(url)
        except http.FetchError as e:
            if e.status == 404:  # edition not yet published
                continue
            raise
        if "to be published" in html[:4000]:  # placeholder page for the coming edition
            continue
        d = out_dir / ("%d-q%d" % (y, q))
        d.mkdir(exist_ok=True)
        (d / "page.html").write_text(html, encoding="utf-8")
        files.append(str(d / "page.html"))
        for path in sorted(set(FILE.findall(html))):
            if "questionnaire" in path and (limit is not None or (d.parent / "questionnaires" / Path(path).name).exists()):
                continue  # the three questionnaires are identical on every page; fetch them once (full run)
            sub = d.parent / "questionnaires" if "questionnaire" in path else d
            sub.mkdir(exist_ok=True)
            dest = sub / Path(path).name
            if not dest.exists():
                http.download(BASE + path, dest)
            files.append(str(dest))
        n += 1
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d editions" % n}
