"""Fetch fed-feds-notes-html: FEDS Notes (short Federal Reserve Board staff research notes, HTML), 2013 to present.

all-years.htm links one index per year (/econres/notes/feds-notes/<YYYY>-index.htm); each index links the notes
as /econres/notes/feds-notes/<slug>-<YYYYMMDD>.html. Each note page is saved whole (full text is in the HTML).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N notes
  limit=None -> every note 2013 to now, resumable (existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

HOST = "https://www.federalreserve.gov"
BASE = HOST + "/econres/notes/feds-notes/"


def years():
    html = http.get_text(BASE + "all-years.htm")
    return sorted(set(re.findall(r'href="/econres/notes/feds-notes/(\d{4})-index\.htm"', html)), reverse=True)


def notes(year):
    html = http.get_text("%s%s-index.htm" % (BASE, year))
    out = []
    for slug in re.findall(r'href="/econres/notes/feds-notes/([a-z0-9-]+\.html)"', html):
        if slug not in out:
            out.append(slug)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for year in years():
        for slug in notes(year):
            if limit is not None and len(files) >= limit:
                break
            dest = out_dir / year / slug
            if not dest.exists():
                http.download(BASE + slug, dest)
            files.append(str(dest))
            total += dest.stat().st_size
        if limit is not None and len(files) >= limit:
            break
    return {"files": files[:60], "records": len(files), "notes": "%.1f MB of note pages" % (total / 1e6)}
