"""Fetch datacite-econ-metadata: DataCite DOI metadata for economics and finance records (REST API, keyless).

  GET https://api.datacite.org/dois?query=subjects.subject:(economics OR finance OR ...)&page[size]=100&page[cursor]=1
DataCite registers DOIs for reports, working papers, theses, datasets and preprints at repositories that do not use
Crossref (university repositories, Zenodo, Dryad, GESIS, ZBW, TIB, figshare, institutional archives). Cursor
pagination follows links.next until it ends; each record is saved as one JSON line (title, creators, publisher,
year, subjects, abstract descriptions, rights, resource type, URL).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N records
  limit=None -> all matching records (about 545,000; 5,500 requests), resumable from a saved cursor file
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.datacite.org/dois"
QUERY = (
    'subjects.subject:(economics OR finance OR "financial economics" OR "stock market" OR "monetary policy" '
    'OR banking OR "financial markets" OR "asset pricing" OR "corporate finance" OR "international trade" '
    "OR macroeconomics OR inflation)"
)
PAGE = 100


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cursor_file = out_dir / "cursor.txt"
    data_file = out_dir / "dois.jsonl"
    total_seen, nxt = 0, None
    if limit is None and cursor_file.exists() and data_file.exists():
        nxt = cursor_file.read_text().strip() or None
        total_seen = sum(1 for _ in open(data_file, encoding="utf-8"))
    mode = "a" if nxt else "w"
    first = {"query": QUERY, "page[size]": PAGE, "page[cursor]": 1}
    meta_total = None
    with open(data_file, mode, encoding="utf-8") as fh:
        while True:
            page = http.get_json(nxt) if nxt else http.get_json(API, params=first)
            meta_total = page.get("meta", {}).get("total", meta_total)
            for rec in page.get("data", []):
                if limit is not None and total_seen >= limit:
                    break
                a = rec.get("attributes", {})
                fh.write(
                    json.dumps(
                        {
                            "doi": rec.get("id"),
                            **{
                                k: a.get(k)
                                for k in (
                                    "titles",
                                    "creators",
                                    "publisher",
                                    "publicationYear",
                                    "subjects",
                                    "descriptions",
                                    "rightsList",
                                    "types",
                                    "url",
                                    "language",
                                    "relatedIdentifiers",
                                )
                            },
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                total_seen += 1
            nxt = page.get("links", {}).get("next")
            if limit is None and nxt:
                cursor_file.write_text(nxt)
            if not nxt or (limit is not None and total_seen >= limit):
                break
    if limit is None and not nxt and cursor_file.exists():
        cursor_file.unlink()
    return {"files": [str(data_file)], "records": total_seen, "notes": "query matches %s records in DataCite" % meta_total}
