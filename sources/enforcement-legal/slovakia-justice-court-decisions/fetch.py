"""Fetch slovakia-justice-court-decisions: published decisions of Slovak courts (obcan.justice.sk, Ministry of Justice).

Open JSON API (no key): https://obcan.justice.sk/pilot/api/ress-isu-service/v1/rozhodnutie
  list     ?size=1000&page=N&vydaniaOd=YYYY-MM-DD&vydaniaDo=YYYY-MM-DD&oblastPravnejUpravyFacetFilter=...
           (guid, court, judge, ECLI, file number, form of decision, legal area, issue date)
  PDF      https://obcan.justice.sk/content/public/item/<second uuid of the guid>   (one text PDF per decision)

The commercial and consumer-credit slice is selected with the legal-area facets below. 4.7 million decisions are published in
all; this fetcher saves the list pages (JSON) and the PDFs of the slice only, since the rest is family, criminal and civil
procedure. Set ALL_AREAS = True to fetch every decision.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N PDFs of the newest month in the slice, plus that month's list page
  limit=None -> month by month from 2005 to today: list pages cached as lists/YYYY-MM-<facet>.json, PDFs in pdf/, resumable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://obcan.justice.sk/pilot/api/ress-isu-service/v1/rozhodnutie"
PDF = "https://obcan.justice.sk/content/public/item/"
ALL_AREAS = False
# (parameter, value) filters that select the commercial / financial slice; each is run separately and de-duplicated by guid
SLICES = [
    ("oblastPravnejUpravyFacetFilter", "Obchodné právo"),
    ("podOblastPravnejUpravyFacetFilter", "Spotrebiteľské zmluvy"),
    ("podOblastPravnejUpravyFacetFilter", "Konkurz"),
    ("podOblastPravnejUpravyFacetFilter", "Poistenie"),
]


def _month_ranges(first_year):
    today = dt.date.today()
    y, m = today.year, today.month
    while (y, m) >= (first_year, 1):
        start = dt.date(y, m, 1)
        end = dt.date(y + (m == 12), (m % 12) + 1, 1) - dt.timedelta(days=1)
        yield start.isoformat(), end.isoformat()
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def _list(start, end, flt, page, size=1000):
    params = {"vydaniaOd": start, "vydaniaDo": end, "page": page, "size": size}
    if flt:
        params[flt[0]] = flt[1]
    return http.get_json(API, params=params)


def _save_pdf(guid, out_dir):
    item = guid.split(":")[-1]
    dest = out_dir / "pdf" / (item + ".pdf")
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        http.download(PDF + item, dest)
    return str(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "lists").mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    slices = [None] if ALL_AREAS else SLICES
    seen = set()
    first = 2005 if limit is None else dt.date.today().year
    for start, end in _month_ranges(first):
        for flt in slices:
            tag = "all" if flt is None else flt[1].replace(" ", "_")
            lst = out_dir / "lists" / ("%s-%s.json" % (start[:7], tag))
            if lst.exists():
                items = json.loads(lst.read_text())
            else:
                items, page = [], 0
                while True:
                    d = _list(start, end, flt, page)
                    got = d.get("rozhodnutieList", [])
                    items += got
                    if len(got) < 1000 or (limit is not None and len(items) >= limit):
                        break
                    page += 1
                lst.write_text(json.dumps(items, ensure_ascii=False))
            files.append(str(lst))
            for it in items:
                if it["guid"] in seen:
                    continue
                seen.add(it["guid"])
                files.append(_save_pdf(it["guid"], out_dir))
                n += 1
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "%d PDFs of the commercial slice, newest month" % n}
    return {"files": files[:20], "records": n, "notes": "%d decisions (PDF) in the slice" % n}
