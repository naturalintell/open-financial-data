"""Fetch nl-rechtspraak-open-data: Dutch court decisions (Open Data van de Rechtspraak).

Two steps, as the publisher documents:
  1. ECLI index   https://data.rechtspraak.nl/uitspraken/zoeken?return=DOC&max=1000&from=N&date=START&date=END
                  (return=DOC restricts to decisions that have published full text)
  2. full text    https://data.rechtspraak.nl/uitspraken/content?id=ECLI:NL:...   (one XML per decision)

Publisher limit: at most 10 requests per second (the shared throttle keeps us at about 5).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent decisions with full text (sort=DESC), one XML file each
  limit=None -> every decision, month by month from 1913 (the earliest decisions; pre-1990 months are sparse), resumable:
                existing XML files are skipped and each month's ECLI list is cached as index/YYYY-MM.txt
"""

import calendar
import datetime as dt
import re
from pathlib import Path

from ofd import http

SEARCH = "https://data.rechtspraak.nl/uitspraken/zoeken"
CONTENT = "https://data.rechtspraak.nl/uitspraken/content"
START_YEAR = 1913
PAGE = 1000


def _index(params):
    text = http.get(SEARCH, params=params).text
    return re.findall(r"<id>(ECLI:[^<]+)</id>", text), text


def _save(ecli, out_dir):
    dest = out_dir / "xml" / (ecli.replace(":", "_") + ".xml")
    if not dest.exists():
        data = http.get(CONTENT, params={"id": ecli}).content
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    return str(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        eclis, _ = _index({"return": "DOC", "max": limit, "from": 0, "sort": "DESC"})
        for e in eclis[:limit]:
            files.append(_save(e, out_dir))
        return {"files": files, "records": len(files), "notes": "%d most recent decisions" % len(files)}
    today = dt.date.today()
    for year in range(today.year, START_YEAR - 1, -1):
        for month in range(12, 0, -1):
            if (year, month) > (today.year, today.month):
                continue
            idx = out_dir / "index" / ("%04d-%02d.txt" % (year, month))
            if idx.exists():
                eclis = idx.read_text().split()
            else:
                eclis, frm = [], 0
                first = "%04d-%02d-01" % (year, month)
                last = "%04d-%02d-%02d" % (year, month, calendar.monthrange(year, month)[1])
                while True:
                    page, text = _index({"return": "DOC", "max": PAGE, "from": frm, "date": [first, last]})
                    eclis += page
                    if len(page) < PAGE:
                        break
                    frm += PAGE
                idx.parent.mkdir(parents=True, exist_ok=True)
                idx.write_text("\n".join(eclis))
            for e in eclis:
                files.append(_save(e, out_dir))
    return {"files": files[:20], "records": len(files), "notes": "%d decisions" % len(files)}
