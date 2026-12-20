"""Fetch ici-investment-company-statistics: the ICI Investment Company Fact Book from icifactbook.org.

The weekly/monthly statistics on www.ici.org sit behind an edge wall that answers 403 to automated
clients, so they are NOT fetched here (see source.json). The separate host icifactbook.org serves the
current Fact Book openly, and keeps the two previous editions online:

  pdf/{yyyy}-factbook.pdf               the whole Fact Book (narrative + charts + tables)
  xls/{yy}-fb-data-{ch1..ch8,app-a}.zip the data tables as Excel workbooks, one zip per chapter

Editions older than the last three live only on www.ici.org (blocked); they are skipped when the PDF 404s.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files of the newest edition(s), newest first
  limit=None -> every file of every edition that exists (resumable: existing files are skipped)
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.icifactbook.org/"
PARTS = ["ch%d" % i for i in range(1, 9)] + ["app-a"]
OLDEST = 2010


def _exists(url):
    try:
        http.get(url, max_bytes=1)
        return True
    except http.FetchError as e:
        if e.status in (403, 404):
            return False
        raise


def _candidates():
    """Yield (relative url) newest edition first; an edition is present when its full PDF exists."""
    for year in range(dt.date.today().year + 1, OLDEST - 1, -1):
        pdf = "pdf/%d-factbook.pdf" % year
        if not _exists(BASE + pdf):
            continue
        yield pdf
        for part in PARTS:
            yield "xls/%02d-fb-data-%s.zip" % (year % 100, part)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for rel in _candidates():
        if limit is not None and n >= limit:
            break
        dest = out_dir / rel.replace("/", "__")
        if not dest.exists():
            try:
                http.download(BASE + rel, dest)
            except http.FetchError as e:
                if e.status in (403, 404):  # a chapter data zip that this edition does not have
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d file(s) from icifactbook.org (PDF and Excel zips)" % n}
