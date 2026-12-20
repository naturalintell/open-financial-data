"""Fetch ia-jstor-early-journal-content-economics: JSTOR Early Journal Content articles of economics and statistics journals
(pre-1923 US, pre-1870 elsewhere), one OCR text per article, hosted by the Internet Archive.

Source: Internet Archive collections jstor_jpoliecon (Journal of Political Economy), jstor_amereconrevi (American Economic Review),
jstor_quarjecon (Quarterly Journal of Economics), jstor_publamereconasso, jstor_economicbulletin, jstor_revieconstat,
jstor_amereconassoquar, jstor_publamerstatasso, jstor_jstatsocilond (Journal of the Statistical Society of London),
jstor_prostatsoclon, jstor_quarpublamerstat, jstor_jamerstatasso, jstor_univjbusi, jstor_jfarmeconomics.
The listing comes from the keyless scrape API (cursor paging; advancedsearch refuses to page past 10,000 results and this set has
about 12,000 articles). The OCR text of each article (ABBYY FineReader 8) is the static file https://archive.org/download/<identifier>/<number>_djvu.txt
where the item identifier is jstor-<number> (item jstor-2338547 holds 2338547_djvu.txt).

fetch(out_dir, limit=None)
  limit=N    -> list the first scrape page, then fetch N articles spread evenly over it, each text capped at 2 MB
  limit=None -> list every article, then download every OCR text, resumable (existing files skipped)
"""

import json
import zlib
from pathlib import Path

from ofd import http

SCRAPE = "https://archive.org/services/search/v1/scrape"
QUERY = (
    "collection:(jstor_jpoliecon OR jstor_amereconrevi OR jstor_quarjecon OR jstor_publamereconasso OR jstor_economicbulletin "
    "OR jstor_revieconstat OR jstor_amereconassoquar OR jstor_publamerstatasso OR jstor_jstatsocilond OR jstor_prostatsoclon "
    "OR jstor_quarpublamerstat OR jstor_jamerstatasso OR jstor_univjbusi OR jstor_jfarmeconomics) AND mediatype:texts"
)
# The scrape API's front-end cache is keyed on `count` alone: give this query a count of its own.
COUNT = 5000 + zlib.crc32(QUERY.encode()) % 4900
FIELDS = "identifier,title,date,collection"


def list_articles(max_pages=None):
    rows, cursor, pages = [], None, 0
    while True:
        params = {"q": QUERY, "fields": FIELDS, "count": COUNT}
        if cursor:
            params["cursor"] = cursor
        d = http.get_json(SCRAPE, params=params, timeout=180)
        items = d.get("items", [])
        if items and not any(str(i.get("identifier", "")).startswith("jstor-") for i in items):
            raise http.FetchError("scrape API returned rows that do not match the query (cache keyed on count)")
        rows += items
        pages += 1
        cursor = d.get("cursor")
        if not cursor or not items or (max_pages and pages >= max_pages):
            return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    docs = list_articles(max_pages=1 if limit is not None else None)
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
                num = i.split("jstor-", 1)[-1]
                http.download(
                    "https://archive.org/download/%s/%s_djvu.txt" % (i, num), dest, max_bytes=2_000_000 if limit is not None else None
                )
            except http.FetchError as e:
                if e.status in (401, 403, 404):  # no OCR text file or access restricted
                    continue
                raise
        got += 1
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d of %d listed articles, %d bytes of OCR text" % (got, len(docs), nbytes)}
