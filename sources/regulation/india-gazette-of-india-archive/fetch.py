"""Fetch india-gazette-of-india-archive: Public Resource's Internet Archive mirror of the Gazette of India
and of Indian state gazettes (about 887,000 issues, OCR text per issue).

Enumeration: the Internet Archive scrape API (cursor paging, keyless) over collection:gazetteofindia.
Text: each item carries one or more *_djvu.txt OCR files (names are NOT always <identifier>_djvu.txt, so the
item's file list is read from https://archive.org/metadata/<identifier> first).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N items spread over six eras (pre-1980 ... 2020+) through advancedsearch with
                random sort, OCR text capped at 2 MB per file
  limit=None -> every item: scrape-API cursor over the whole collection, index.jsonl, then every OCR text file
                (resumable: existing files are skipped; a progress cursor is kept in cursor.txt)
"""

import json
import re
from pathlib import Path

from ofd import http

COLL = "collection:gazetteofindia"
SEARCH = "https://archive.org/advancedsearch.php"
SCRAPE = "https://archive.org/services/search/v1/scrape"
ERAS = [(1800, 1979), (1980, 1999), (2000, 2009), (2010, 2015), (2016, 2019), (2020, 2030)]


def _safe(s):
    return re.sub(r"[^\w.-]", "_", s)


def _text_files(identifier):
    """Names of the OCR text files of one item (may be several for multi-volume items)."""
    m = http.get_json("https://archive.org/metadata/" + identifier)
    return [f["name"] for f in m.get("files", []) if f["name"].endswith("_djvu.txt")]


def _sample_items(limit):
    per = max(1, -(-limit // len(ERAS)))
    out = []
    for lo, hi in ERAS:
        d = http.get_json(
            SEARCH,
            params={
                "q": "%s AND year:[%d TO %d]" % (COLL, lo, hi),
                "fl[]": ["identifier", "title", "date", "creator"],
                "rows": per,
                "sort[]": "random",
                "output": "json",
            },
        )
        out += d["response"]["docs"]
    return out[:limit]


def _all_items(out_dir):
    """Cursor-page through the whole collection, appending to index.jsonl; returns iterator of dicts."""
    idx = out_dir / "index.jsonl"
    cur = out_dir / "cursor.txt"
    cursor = cur.read_text().strip() if cur.exists() else None
    while True:
        params = {"q": COLL, "fields": "identifier,title,date,creator,item_size", "count": 10000}
        if cursor:
            params["cursor"] = cursor
        d = http.get_json(SCRAPE, params=params)
        with idx.open("a", encoding="utf-8") as fh:
            for it in d.get("items", []):
                fh.write(json.dumps(it, ensure_ascii=False) + "\n")
                yield it
        cursor = d.get("cursor")
        if not cursor:
            return
        cur.write_text(cursor)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    tdir = out_dir / "text"
    tdir.mkdir(parents=True, exist_ok=True)
    items = _sample_items(limit) if limit is not None else _all_items(out_dir)
    files, got, nbytes = [], 0, 0
    for it in items:
        ident = it["identifier"]
        try:
            names = _text_files(ident)
        except http.FetchError:
            continue
        for name in names:
            dest = tdir / (_safe(ident) + "__" + _safe(name))
            if not dest.exists():
                try:
                    http.download(
                        "https://archive.org/download/%s/%s" % (ident, name.replace(" ", "%20")),
                        dest,
                        max_bytes=2_000_000 if limit is not None else None,
                    )
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            got += 1
            nbytes += dest.stat().st_size
            files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d OCR text files, %d bytes" % (got, nbytes)}
