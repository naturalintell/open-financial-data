"""Fetch internet-archive-sim-finance-periodicals: Internet Archive "Serials in Microfilm" (SIM) issues of finance, banking,
insurance, economics and business periodicals, 1794-1963, as OCR text.

Source: Internet Archive scrape API (https://archive.org/services/search/v1/scrape, cursor paging, keyless) for the issue
list, and https://archive.org/download/<id>/<id>_djvu.txt for the OCR text of each issue (one file per issue, about 3 KB
of text per scanned page). Each SIM issue is an item named sim_<publication>_<date>_<volume>_<issue>.
  items.jsonl     one row per issue (identifier, title, date, imagecount, item_size)
  texts/<id>.txt  the OCR text of the issue
The Commercial and Financial Chronicle (collection pub_commercial-and-financial-chronicle) is excluded because the
archive-org-commercial-financial-chronicle source already holds it; non-financial "economics" titles (medical economics,
economic geology, entomology, home economics, school business affairs and similar) are dropped by EXCLUDE.
fetch(out_dir, limit=None)
  limit=N    -> sample: list the first two pages of issues, then fetch the OCR text of N issues spread evenly over them
  limit=None -> list every issue (cursor paging, about 5,750 per page, 11 pages), then download every OCR text, resumable
               (OFD_SKIP_FULLTEXT=1 lists only). About 60,000 issues at the archive's polite 1 request per second is ~17 hours.
"""

import json
import os
import re
import urllib.parse
import zlib
from pathlib import Path

from ofd import http

http.set_min_interval("archive.org", 1.0)
SCRAPE = "https://archive.org/services/search/v1/scrape"
QUERY = (
    "collection:(sim_microfilm) AND mediatype:texts AND date:[1000-01-01 TO 1963-12-31] AND "
    "-collection:(pub_commercial-and-financial-chronicle) AND "
    "title:(bank* OR banker* OR financ* OR econom* OR insurance OR investor* OR money OR credit OR accountant* OR "
    'accounting OR commerce OR commercial OR business OR "stock exchange" OR securities OR "wall street" OR taxation)'
)
# The scrape API's front-end cache is keyed on `count` alone: give this query a count of its own.
COUNT = 5000 + zlib.crc32(QUERY.encode()) % 4900
FIELDS = "identifier,title,date,imagecount,item_size"
EXCLUDE = re.compile(
    r"medical-econ|economic-geolog|entomolog|home-econ|family-and|fisheries|tv-screen|motor|fertilizer|"
    r"carrier|contracting|education|school|alimda|college-and-univ|ca-magazine|intheblack|practical-home"
)


def _pub(identifier):
    m = re.match(r"sim_(.+?)_(\d{4}|[a-z]+-)", identifier)
    return m.group(1) if m else identifier


def list_issues(max_pages=None):
    rows, cursor, pages = [], None, 0
    while True:
        params = {"q": QUERY, "fields": FIELDS, "count": COUNT}
        if cursor:
            params["cursor"] = cursor
        d = http.get_json(SCRAPE, params=params, timeout=180)
        items = d.get("items", [])
        if items and not any(str(i.get("identifier", "")).startswith(("sim_", "per_")) for i in items):
            raise http.FetchError("scrape API returned rows that do not match the query (cache keyed on count)")
        rows += [i for i in items if i["identifier"].startswith("sim_") and not EXCLUDE.search(_pub(i["identifier"]))]
        pages += 1
        cursor = d.get("cursor")
        if not cursor or not items or (max_pages and pages >= max_pages):
            break
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "texts").mkdir(parents=True, exist_ok=True)
    rows = list_issues(max_pages=2 if limit is not None else None)
    with open(out_dir / "items.jsonl", "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    files = [str(out_dir / "items.jsonl")]
    if limit is not None:
        step = max(1, len(rows) // max(limit, 1))
        todo = rows[::step][:limit]
    else:
        todo = [] if os.environ.get("OFD_SKIP_FULLTEXT") else rows
    got = 0
    for r in todo:
        ident = r["identifier"]
        dest = out_dir / "texts" / (ident + ".txt")
        if not dest.exists():
            try:
                http.download("https://archive.org/download/%s/%s_djvu.txt" % (ident, urllib.parse.quote(ident)), str(dest))
            except http.FetchError:
                continue
        files.append(str(dest))
        got += 1
    return {"files": files, "records": len(rows), "notes": "%d issues listed; %d OCR texts downloaded" % (len(rows), got)}
