"""Fetch ia-mcgill-canadian-corporate-reports: corporate annual reports and financial statements on the Internet Archive,
1820s-1990s: McGill University Library's "Canadian Corporate Reports" (8,173 items) and Columbia University's "Historical
Corporate Reports" (55 bound volumes of New York company reports).

Internet Archive full text. The listing is the keyless advancedsearch API (one query per collection). The OCR text is the
static file <name>_djvu.txt of each item. McGill items name their files after the McGill record number, not the item
identifier: item McGillLibrary-637811-43225 holds 637811_djvu.txt. Columbia items use <identifier>_djvu.txt. The fetcher
tries <identifier>_djvu.txt, then the McGill record number, and as a last resort reads the item's file list from
https://archive.org/metadata/<identifier>.

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly over the date-sorted merged list (so the sample spans eras), each text capped at 2 MB
  limit=None -> every item's OCR text plus index.jsonl (search metadata); resumable, existing files skipped
"""

import json
from pathlib import Path

from ofd import http

SEARCH = "https://archive.org/advancedsearch.php"
COLLECTIONS = ["canadian-corporate-reports", "culcorporatereports"]
FIELDS = ["identifier", "title", "date", "creator", "publisher", "downloads"]


def _list(collection):
    docs, page = [], 1
    while True:
        data = http.get_json(
            SEARCH,
            params={
                "q": "collection:" + collection + " AND mediatype:texts",
                "fl[]": FIELDS,
                "rows": 1000,
                "page": page,
                "sort[]": "date asc",
                "output": "json",
            },
        )["response"]
        for d in data["docs"]:
            d["collection"] = collection
        docs += data["docs"]
        if not data["docs"] or len(docs) >= data["numFound"]:
            return docs
        page += 1


def _text_names(identifier):
    names = [identifier + "_djvu.txt"]
    parts = identifier.split("-")
    if identifier.startswith("McGillLibrary-") and len(parts) >= 3:
        names.append(parts[1] + "_djvu.txt")
    return names


def _download(identifier, dest, cap):
    for name in _text_names(identifier):
        try:
            http.download("https://archive.org/download/%s/%s" % (identifier, name), dest, max_bytes=cap)
            return True
        except http.FetchError as e:
            if e.status not in (401, 403, 404):
                raise
    try:  # last resort: ask the item metadata which file is the OCR text
        meta = http.get_json("https://archive.org/metadata/" + identifier)
    except http.FetchError:
        return False
    for f in meta.get("files", []):
        if f.get("name", "").endswith("_djvu.txt"):
            try:
                http.download("https://archive.org/download/%s/%s" % (identifier, f["name"]), dest, max_bytes=cap)
                return True
            except http.FetchError as e:
                if e.status not in (401, 403, 404):
                    raise
    return False


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    docs = []
    for c in COLLECTIONS:
        docs += _list(c)
    docs.sort(key=lambda d: (d.get("date") or "9999", d["identifier"]))
    (out_dir / "index.jsonl").write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in docs), encoding="utf-8")
    pick = docs
    if limit is not None:
        step = len(docs) / float(max(1, limit))
        pick = [docs[int(k * step)] for k in range(min(limit, len(docs)))]
    files, got, nbytes = [str(out_dir / "index.jsonl")], 0, 0
    for d in pick:
        i = d["identifier"]
        dest = out_dir / "text" / (i + ".txt")
        if not dest.exists() and not _download(i, dest, 2_000_000 if limit is not None else None):
            continue
        got += 1
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d of %d items, %d bytes of OCR text" % (got, len(docs), nbytes)}
