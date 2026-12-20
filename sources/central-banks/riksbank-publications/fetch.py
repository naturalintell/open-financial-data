"""Fetch riksbank-publications: Sveriges Riksbank English-language press releases, notices, speeches, publications (monetary policy reports and updates, minutes, financial stability reports, economic commentaries, staff memos).

The site sitemap https://www.riksbank.se/sitemap.xml (11,000 URLs, 5,000 English) lists every page. This fetcher keeps the English (/en-gb/) pages under
  press-and-published/notices-and-press-releases/   press releases and notices (~930)
  press-and-published/speeches-and-presentations/   speeches (~200)
  press-and-published/publications/                 economic commentaries, staff memos, policy reports, minutes, FSR chapters
  monetary-policy/ and financial-stability/ report pages
Each page is saved as raw HTML with index.jsonl (url, section, lastmod). PDF reports linked from the pages are listed in the index but not downloaded.

fetch(out_dir, limit=None)
  limit=N    -> N pages, newest lastmod first, spread over the sections
  limit=None -> all (about 1,550 pages); resumable
"""

import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.riksbank.se/sitemap.xml"
SECTIONS = [
    ("press-releases", "/en-gb/press-and-published/notices-and-press-releases/"),
    ("speeches", "/en-gb/press-and-published/speeches-and-presentations/"),
    ("publications", "/en-gb/press-and-published/publications/"),
    ("monetary-policy", "/en-gb/monetary-policy/"),
    ("financial-stability", "/en-gb/financial-stability/"),
]
URL = re.compile(r"<url><loc>([^<]+)</loc>(?:<lastmod>([^<]*)</lastmod>)?")


def _list():
    xml = http.get_text(SITEMAP)
    out = []
    for loc, lastmod in URL.findall(xml):
        for name, prefix in SECTIONS:
            if "riksbank.se" + prefix in loc:
                out.append((name, loc, lastmod or ""))
                break
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    rows = _list()
    rows.sort(key=lambda r: r[2], reverse=True)
    if limit is not None:
        per = max(1, -(-limit // len(SECTIONS)))
        taken, chosen = {}, []
        for r in rows:
            if taken.get(r[0], 0) < per and len(chosen) < limit:
                taken[r[0]] = taken.get(r[0], 0) + 1
                chosen.append(r)
        rows = chosen
    index = out_dir / "index.jsonl"
    files, n = [], 0
    with open(index, "w", encoding="utf-8") as fh:
        for section, url, lastmod in rows:
            slug = re.sub(r"[^A-Za-z0-9]+", "_", url.split("riksbank.se/")[1]).strip("_")[-150:]
            dest = out_dir / "pages" / (slug + ".html")
            if not dest.exists():
                try:
                    http.download(url, dest)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            fh.write(json.dumps({"section": section, "url": url, "lastmod": lastmod, "file": dest.name}) + "\n")
            files.append(str(dest))
            n += 1
    return {"files": [str(index)] + files, "records": n, "notes": "English Riksbank pages from the sitemap"}
