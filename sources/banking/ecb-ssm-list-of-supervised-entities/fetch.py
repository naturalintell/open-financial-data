"""Fetch ecb-ssm-list-of-supervised-entities: the ECB Banking Supervision list of supervised entities (SSM).

Each snapshot is an Excel workbook (ssm.listofsupervisedentities<YYYYMM>.en.xlsx) listing the significant supervised
entities and groups under direct ECB supervision (name, country, LEI, MFI/RIAD code, ground for significance, (M)FH
status, branches) plus the less significant institutions with their national competent authority, and an "annex of
changes" PDF. Snapshots are published a few times a year; the page links the current one and older ones keep their
URL pattern.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest snapshots (xlsx only)
  limit=None -> every snapshot found for 2014-present (xlsx + annex-of-changes PDF; resumable)
"""

import datetime
import re
from pathlib import Path

from ofd import http

BASE = "https://www.bankingsupervision.europa.eu/ecb/pub/pdf/"
INDEX = "https://www.bankingsupervision.europa.eu/banking/list/html/index.en.html"


def _exists(url):
    try:
        http.head(url)
        return True
    except http.FetchError as e:
        if e.status in (403, 404, 405):
            return False
        raise


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(INDEX)
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    stamps = []
    for m in re.findall(r"ssm\.listofsupervisedentities(\d{6})", html):
        if m not in stamps:
            stamps.append(m)
    today = datetime.date.today()
    y, mth = today.year, today.month
    while (y, mth) >= (2014, 1):
        s = "%d%02d" % (y, mth)
        if s not in stamps:
            stamps.append(s)
        mth -= 1
        if mth == 0:
            y, mth = y - 1, 12
    stamps = sorted(set(stamps), reverse=True)
    files, n = [str(out_dir / "index.html")], 0
    for s in stamps:
        if limit is not None and n >= limit:
            break
        for suffix in (".en.xlsx",) if limit is not None else (".en.xlsx", "_annex_changes.en.pdf"):
            url = "%sssm.listofsupervisedentities%s%s" % (BASE, s, suffix)
            dest = out_dir / url.rsplit("/", 1)[-1]
            if not dest.exists():
                if not _exists(url):
                    continue
                http.download(url, dest, retries=2)
            files.append(str(dest))
            if suffix.endswith("xlsx"):
                n += 1
    return {"files": files, "records": n, "notes": "%d dated snapshots downloaded (candidate months tried back to 2014-01)" % n}
