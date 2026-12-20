"""Fetch internet-archive-econ-books: Internet Archive digitised English-language books and reports on economics, finance,
banking, accounting, commerce, taxation, insurance, political economy, business and law (OCR full text).

Source: Internet Archive scrape API (https://archive.org/services/search/v1/scrape, cursor paging, keyless) for the item
list, and https://archive.org/download/<id>/<id>_djvu.txt for the OCR text of each item (falls back to the file list at
https://archive.org/metadata/<id>/files when the usual name does not exist). Items flagged access-restricted
(lending-library scans) are excluded by the query.
  items.jsonl         one search row per item (identifier, title, date, subject, creator, licenseurl, item_size, imagecount)
  texts/<id>.txt      the OCR text
fetch(out_dir, limit=None)
  limit=N    -> sample: first N items listed, OCR text of the first min(5, N) that have a text file
  limit=None -> list all items (cursor paging, 10,000 per page) then download every OCR text, resumable
               (OFD_SKIP_FULLTEXT=1 lists only). Expect ~200k items; keep to the documented ~1 request/second.
"""

import json
import os
import urllib.parse
import zlib
from pathlib import Path

from ofd import http

http.set_min_interval("archive.org", 1.0)
SCRAPE = "https://archive.org/services/search/v1/scrape"
QUERY = (
    "mediatype:texts AND -access-restricted-item:true AND language:eng AND (subject:economics OR subject:finance OR "
    'subject:banking OR subject:accounting OR subject:commerce OR subject:taxation OR subject:"political economy" OR '
    "subject:insurance OR subject:law OR subject:business)"
)
# The scrape API's front-end cache is keyed on `count` alone (the first query seen for a given count is served to every
# later query with that count, and count=100 returns a single canned item). Give this query a count of its own so
# another client's query cannot be served back to us.
COUNT = 5000 + zlib.crc32(QUERY.encode()) % 4900
KEYWORDS = ("econom", "financ", "bank", "account", "commerc", "tax", "insur", "law", "business")
FIELDS = "identifier,title,date,subject,creator,licenseurl,item_size,imagecount,downloads,publisher"


def _text_url(ident):
    guess = "https://archive.org/download/%s/%s_djvu.txt" % (ident, ident)
    return guess


def _download_text(ident, dest):
    try:
        http.download(_text_url(ident), str(dest))
        return True
    except http.FetchError as e:
        if e.status != 404:
            return False
    try:
        meta = http.get_json("https://archive.org/metadata/%s/files" % ident)
    except http.FetchError:
        return False
    for f in meta.get("result", []):
        if f.get("name", "").endswith("_djvu.txt"):
            try:
                http.download("https://archive.org/download/%s/%s" % (ident, urllib.parse.quote(f["name"])), str(dest))
                return True
            except http.FetchError:
                return False
    return False


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "texts").mkdir(parents=True, exist_ok=True)
    items = out_dir / "items.jsonl"
    rows = []
    cursor = None
    total = None
    while True:
        params = {"q": QUERY, "fields": FIELDS, "count": COUNT}
        if cursor:
            params["cursor"] = cursor
        d = http.get_json(SCRAPE, params=params, timeout=180)
        total = d.get("total", total)
        items_ = d.get("items", [])
        if items_ and not any(any(k in str(it.get("subject", "")).lower() for k in KEYWORDS) for it in items_):
            raise http.FetchError("scrape API returned rows that do not match the query (cache keyed on count)")
        rows += items_
        cursor = d.get("cursor")
        if not cursor or not d.get("items") or (limit is not None and len(rows) >= limit):
            break
    if limit is not None:
        rows = rows[:limit]
    with open(items, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    files = [str(items)]
    want = min(5, limit) if limit is not None else (0 if os.environ.get("OFD_SKIP_FULLTEXT") else len(rows))
    got = 0
    for r in rows:
        if got >= want:
            break
        dest = out_dir / "texts" / (r["identifier"] + ".txt")
        if dest.exists() or _download_text(r["identifier"], dest):
            files.append(str(dest))
            got += 1
    return {"files": files, "records": len(rows), "notes": "%s items match; %d OCR texts downloaded" % (total, got)}
