"""Fetch archive-org-government-acfr-and-audited-reports: Internet Archive OCR text of US state and local government
Comprehensive Annual Financial Reports (CAFR / ACFR) and the 'financialaudits' collection of audited statements.

Keyless. For every item matching one advancedsearch query the OCR text file (<name>_djvu.txt, found through the
item metadata because the file name is often not the identifier) is saved, with the search metadata in index.jsonl.

  query: mediatype:texts AND (collection:financialaudits OR title:"comprehensive annual financial report"
         OR title:"annual comprehensive financial report" OR title:"comprehensive annual financial reports")

  limit=N    -> N items spread evenly over the date-sorted result list (spans 1990s to 2025), each text capped at 2 MB
  limit=None -> every item's OCR text (resumable: existing files skipped)
"""

import json
import re
from pathlib import Path

from ofd import http
from ofd.kit import archive_org

QUERY = (
    'mediatype:texts AND (collection:financialaudits OR title:("comprehensive annual financial report") '
    'OR title:("annual comprehensive financial report") OR title:("comprehensive annual financial reports"))'
)
FIELDS = ["identifier", "title", "date", "year", "creator", "publisher", "collection", "downloads", "item_size"]


def _text_name(identifier):
    meta = http.get_json("https://archive.org/metadata/" + identifier)
    names = [f["name"] for f in meta.get("files", []) if f["name"].endswith("_djvu.txt")]
    return names[0] if names else None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    docs = archive_org.search(QUERY, FIELDS, sort="identifier asc")
    (out_dir / "index.jsonl").write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in docs), encoding="utf-8")
    pick = docs
    if limit is not None:
        docs_by_year = sorted(docs, key=lambda d: str(d.get("year") or d.get("date") or ""))
        step = max(1, len(docs_by_year) // max(1, limit))
        pick = docs_by_year[::step][:limit]
    files, got, nbytes = [str(out_dir / "index.jsonl")], 0, 0
    for d in pick:
        i = d["identifier"]
        dest = out_dir / "text" / (re.sub(r"[^A-Za-z0-9._-]", "_", i) + ".txt")
        if not dest.exists():
            name = _text_name(i)
            if not name:
                continue
            try:
                http.download(
                    "https://archive.org/download/%s/%s" % (i, name.replace(" ", "%20")),
                    dest,
                    max_bytes=2_000_000 if limit is not None else None,
                )
            except http.FetchError as e:
                if e.status in (401, 403, 404):  # no OCR text or access-restricted item
                    continue
                raise
        got += 1
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d of %d matching items, %d bytes of OCR text" % (got, len(docs), nbytes)}
