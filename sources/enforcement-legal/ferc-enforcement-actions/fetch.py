"""Fetch ferc-enforcement-actions: FERC Office of Enforcement orders, settlements and civil penalty assessments.

ferc.gov (the curated civil-penalties page) sits behind a Cloudflare challenge and is NOT used. Every enforcement order is also
filed in the FERC eLibrary, whose web app calls a keyless JSON endpoint (no bot protection, no key):
  POST https://elibrary.ferc.gov/eLibraryWebAPI/api/Search/AdvancedSearch      (index; same endpoint as ferc-elibrary-filings)
  POST https://elibrary.ferc.gov/eLibraryWebAPI/api/File/DownloadP8File        body {"fileidLst": [fileId]}  -> the file bytes
Enforcement matters live in "IN" (investigation) dockets, e.g. IN12-10-000 (Lincoln Paper and Tissue civil penalty).

Method (same for sample and full run):
  1. Discovery: text searches ("stipulation and consent agreement", "civil penalty", "order to show cause", ...) over filing-date
     windows; every hit whose docket number looks like IN<yy>-<n> adds that docket to the set.
  2. Per docket: one search by docket number returns every public filing in it; saved as dockets/<docket>.jsonl.
  3. Files: the attached files of every Issuance (orders, notices) and of any filing whose description mentions a stipulation,
     consent agreement, penalty or settlement are downloaded (skipped when present, so the run is resumable).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: discovery over the current and previous year only, the N newest dockets (docket index + order files)
  limit=None -> discovery over every year 2002..now, every docket found, all matching files
"""

import datetime as dt
import json
import re
import time
from pathlib import Path

from ofd import http

API = "https://elibrary.ferc.gov/eLibraryWebAPI/api"
LIBRARIES = ["electric", "gas", "hydro", "oil", "general"]
QUERIES = [
    "stipulation and consent agreement",
    "civil penalty",
    "order to show cause",
    "notice of alleged violations",
    "Office of Enforcement",
    "manipulation",
]
DOCKET = re.compile(r"^(IN\d{2}-\d+)", re.I)
WANT = re.compile(r"stipulation|consent agreement|penalt|settlement|show cause|violation|manipulation", re.I)
FIRST_YEAR = 2002
MAX_FILE = 40_000_000


def _post(path, body, raw=False, tries=4):
    for attempt in range(tries):
        try:
            r = http.get("%s/%s" % (API, path), json_body=body, method="POST", retries=2)
            return r.content if raw else r.json()
        except http.FetchError as e:
            if attempt == tries - 1 or (e.status is not None and e.status < 500):
                raise
            time.sleep(4 * (attempt + 1))


def _search(text, start=None, end=None, docket=None, page=0, per=100):
    body = {
        "searchText": text or "*",
        "searchFullText": False,
        "searchDescription": True,
        "dateSearches": [{"dateType": "filed_date", "startDate": start, "endDate": end}] if start else [],
        "availability": None,
        "affiliations": [],
        "categories": [],
        "libraries": LIBRARIES,
        "accessionNumber": None,
        "eFiling": False,
        "docketSearches": [{"docketNumber": docket, "subDocketNumbers": []}] if docket else [],
        "resultsPerPage": per,
        "curPage": page,
        "classTypes": [],
        "sortBy": "",
        "groupBy": "NONE",
        "idolResultID": "",
        "allDates": not start,
    }
    d = _post("Search/AdvancedSearch", body)
    if not d.get("success"):
        raise http.FetchError("FERC search failed: %s" % d.get("errorMessage"), None, API)
    return d


def _all(**kw):
    hits, page = [], 0
    while True:
        d = _search(page=page, **kw)
        hits += d.get("searchHits") or []
        if not d.get("searchHits") or len(hits) >= d.get("totalHits", 0):
            return hits
        page += 1


def _dockets_in(hits):
    out = set()
    for h in hits:
        for dn in h.get("docketNumbers") or []:
            m = DOCKET.match(dn)
            if m:
                out.add(m.group(1).upper())
    return out


def _key(d):  # IN12-10 -> (2012, 10); two-digit years 02..99 -> 2002..; sorts newest first when reversed
    yy, n = d[2:].split("-")
    return (int(yy) + (1900 if int(yy) > 80 else 2000), int(n))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "dockets").mkdir(parents=True, exist_ok=True)
    (out_dir / "files").mkdir(exist_ok=True)
    this = dt.date.today().year
    years = [this, this - 1] if limit is not None else list(range(this, FIRST_YEAR - 1, -1))
    found = set()
    for y in years:
        for q in QUERIES:
            found |= _dockets_in(_all(text=q, start="%d-01-01" % y, end="%d-12-31" % y))
        if limit is not None and len(found) >= limit:
            break
    dockets = sorted(found, key=_key, reverse=True)
    if limit is not None:
        dockets = dockets[:limit]
    files, nfiles, nrec = [], 0, 0
    for dn in dockets:
        idx = out_dir / "dockets" / (dn + ".jsonl")
        if idx.exists() and limit is None and _key(dn)[0] < this - 1:
            hits = [json.loads(l) for l in open(idx, encoding="utf-8") if l.strip()]
        else:
            hits = _all(text="*", docket=dn)
            idx.write_text("".join(json.dumps(h, ensure_ascii=False) + "\n" for h in hits), encoding="utf-8")
        files.append(str(idx))
        nrec += len(hits)
        for h in hits:
            if not (h.get("category") == "Issuance" or WANT.search(h.get("description") or "")):
                continue
            acc = h.get("acesssionNumber") or h.get("accessionNumber") or "unknown"
            for t in h.get("transmittals") or []:
                if (t.get("fileSize") or 0) > MAX_FILE:
                    continue
                name = re.sub(r"[^A-Za-z0-9._-]+", "_", t.get("fileName") or "file")
                dest = out_dir / "files" / ("%s__%s__%s" % (dn, acc, name))
                if not dest.exists():
                    try:
                        dest.write_bytes(_post("File/DownloadP8File", {"fileidLst": [t["fileId"]]}, raw=True))
                    except http.FetchError:
                        continue
                files.append(str(dest))
                nfiles += 1
    return {
        "files": files,
        "records": nrec,
        "notes": "%d IN dockets, %d filings indexed, %d files downloaded" % (len(dockets), nrec, nfiles),
    }
