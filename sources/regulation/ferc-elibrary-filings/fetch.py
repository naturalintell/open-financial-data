"""Fetch ferc-elibrary-filings: FERC eLibrary index of every docketed filing and issuance (metadata).

The eLibrary web app calls an undocumented but keyless JSON endpoint:
  POST https://elibrary.ferc.gov/eLibraryWebAPI/api/Search/AdvancedSearch
Required quirks (found by experiment, December 2026): dateType must be snake_case (filed_date | posted_date |
created_date); libraries must list the libraries to search (an empty list returns nothing); dates may be YYYY-MM-DD.
Each hit carries the accession number, description, category, document class/type, filed/issued/posted dates,
docket numbers, authors/affiliations and the file list (fileId, name, type, size). Big date windows sometimes
return HTTP 520, so the full run works one day at a time. File download endpoint
(/api/File/DownloadP8File) is POST-only and its body format was not confirmed, so this fetcher saves the index only.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent filings (walks back day by day from today)
  limit=None -> every filing day by day from 1980-01-01, resumable: one JSONL file per day, existing days skipped
"""

import datetime as dt
import json
import time
from pathlib import Path

from ofd import http

URL = "https://elibrary.ferc.gov/eLibraryWebAPI/api/Search/AdvancedSearch"
LIBRARIES = ["electric", "gas", "hydro", "oil", "general"]
PAGE = 1000
START = dt.date(1980, 1, 1)


def _search(day, page, per):
    body = {
        "searchText": "*",
        "searchFullText": False,
        "searchDescription": True,
        "dateSearches": [{"dateType": "filed_date", "startDate": day, "endDate": day}],
        "availability": None,
        "affiliations": [],
        "categories": [],
        "libraries": LIBRARIES,
        "accessionNumber": None,
        "eFiling": False,
        "docketSearches": [],
        "resultsPerPage": per,
        "curPage": page,
        "classTypes": [],
        "sortBy": "",
        "groupBy": "NONE",
        "idolResultID": "",
        "allDates": False,
    }
    d = http.get(URL, json_body=body, method="POST").json()
    if not d.get("success"):
        raise http.FetchError("FERC search failed: %s" % d.get("errorMessage"), None, URL)
    return d


def _day(day, per_page):
    hits, page = [], 0
    while True:
        d = _search(day, page, per_page)
        hits += d["searchHits"]
        if not d["searchHits"] or len(hits) >= d["totalHits"]:
            return hits
        page += 1


def _day_retry(day, per_page, tries=4):
    """_day with backoff: the endpoint sometimes answers a transient HTTP 520 for a day that works on retry."""
    for attempt in range(tries):
        try:
            return _day(day, per_page if attempt < 2 else min(per_page, 200))
        except http.FetchError:
            if attempt == tries - 1:
                raise
            time.sleep(5 * (attempt + 1))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    day = dt.date.today()
    files, n, failed = [], 0, []
    while day >= START and (limit is None or n < limit):
        iso = day.isoformat()
        dest = out_dir / iso[:4] / (iso + ".jsonl")
        if dest.exists():
            n += sum(1 for _ in open(dest, encoding="utf-8"))
        elif day.weekday() < 5 or limit is None:
            try:
                hits = _day_retry(iso, PAGE if limit is None else min(PAGE, limit - n))
            except http.FetchError:
                if limit is not None:
                    raise
                failed.append(iso)  # leave no file so the next run retries this day
                day -= dt.timedelta(days=1)
                continue
            if hits:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text("".join(json.dumps(h, ensure_ascii=False) + "\n" for h in hits), encoding="utf-8")
                files.append(str(dest))
                n += len(hits)
        day -= dt.timedelta(days=1)
    note = "%d filings in %d day files" % (n, len(files))
    if failed:
        note += "; %d days kept failing and were skipped (rerun to retry): %s" % (len(failed), ", ".join(failed[:10]))
    return {"files": files[:20], "records": n, "notes": note}
