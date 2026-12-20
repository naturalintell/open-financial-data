"""Fetch ia-sec-file-microfiche-pre-edgar-filings: SEC-File microfiche of 10-K, 10-Q and other SEC filings, 1974-1997, OCR text.

Source: Internet Archive collection "securities-exchange-commission" (63,612 scanned microfiche envelopes, "micro_IA..." items).
Each fiche holds about nine filings (the OCR text starts with an index card listing company, form and period) published by
Q-Data Corporation's SEC-File service, which reproduced filings made on paper before EDGAR. IA ran Tesseract on every frame.
The OCR text is the static file https://archive.org/download/<identifier>/<identifier>_djvu.txt (about 0.5 MB per fiche).
The listing comes from the keyless scrape API (cursor paging, 5,000 items per page, about 13 pages).

  index.jsonl   one row per fiche (identifier, date, volume, imagecount, item_size, catalog_number, boxid)
  text/<id>.txt the OCR text of the fiche

fetch(out_dir, limit=None)
  limit=N    -> list the first page of the collection, then fetch N fiches spread evenly over it, text capped at 3 MB each
  limit=None -> list every fiche, then download every OCR text file, resumable (existing files skipped)
"""

import json
import zlib
from pathlib import Path

from ofd import http

SCRAPE = "https://archive.org/services/search/v1/scrape"
QUERY = "collection:securities-exchange-commission AND mediatype:texts"
# The scrape API's front-end cache is keyed on `count` alone: give this query a count of its own.
COUNT = 5000 + zlib.crc32(QUERY.encode()) % 4900
FIELDS = "identifier,date,volume,imagecount,item_size,catalog_number,boxid"


def list_fiches(max_pages=None):
    rows, cursor, pages = [], None, 0
    while True:
        params = {"q": QUERY, "fields": FIELDS, "count": COUNT}
        if cursor:
            params["cursor"] = cursor
        d = http.get_json(SCRAPE, params=params, timeout=180)
        items = d.get("items", [])
        if items and not any(str(i.get("identifier", "")).startswith("micro_") for i in items):
            raise http.FetchError("scrape API returned rows that do not match the query (cache keyed on count)")
        rows += items
        pages += 1
        cursor = d.get("cursor")
        if not cursor or not items or (max_pages and pages >= max_pages):
            return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    docs = list_fiches(max_pages=1 if limit is not None else None)
    (out_dir / "index.jsonl").write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in docs), encoding="utf-8")
    pick = docs
    if limit is not None:
        step = len(docs) / float(max(1, limit))
        pick = [docs[int(k * step)] for k in range(min(limit, len(docs)))]
    files, got, nbytes = [str(out_dir / "index.jsonl")], 0, 0
    for d in pick:
        i = d["identifier"]
        dest = out_dir / "text" / (i + ".txt")
        if not dest.exists():
            try:
                http.download(
                    "https://archive.org/download/%s/%s_djvu.txt" % (i, i), dest, max_bytes=3_000_000 if limit is not None else None
                )
            except http.FetchError as e:
                if e.status in (401, 403, 404):  # no OCR text file or access restricted
                    continue
                raise
        got += 1
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d fiches fetched of %d listed, %d bytes of OCR text" % (got, len(docs), nbytes)}
