"""Fetch boe-publications-corpus: speeches, staff working papers, Quarterly Bulletin articles, Financial Stability Reports and Bank Overground from the Bank of England website.

The Bank publishes a full XML sitemap (https://www.bankofengland.co.uk/_api/sitemap/getsitemap, ~15,000 URLs,
~2.5 MB). This fetcher filters it to the first path segments in SECTIONS, saves each page's raw HTML under
pages/, the first linked PDF under pdf/ (where the full text lives), and writes index.jsonl (url, section, lastmod, PDF links found on the page). robots.txt does not
disallow these sections (it disallows /boeapps/iadb, which is therefore NOT fetched).

fetch(out_dir, limit=None)
  limit=N    -> the N most recently modified matching pages
  limit=None -> every matching page (about 5,400 pages); resumable, existing files are skipped
"""

import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.bankofengland.co.uk/_api/sitemap/getsitemap"
SECTIONS = (
    "speech",
    "working-paper",
    "quarterly-bulletin",
    "financial-stability-report",
    "bank-overground",
    "financial-stability-paper",
    "paper",
    "explainers",
    "research",
)
URL = re.compile(r"<url><loc>([^<]+)</loc>(?:<lastmod>([^<]*)</lastmod>)?")
PDF = re.compile(r'href="([^"]+\.pdf)"', re.I)
BASE = "https://www.bankofengland.co.uk"


def _urls():
    xml = http.get_text(SITEMAP)
    out = []
    for loc, lastmod in URL.findall(xml):
        parts = loc.split("/")
        if len(parts) > 4 and parts[3] in SECTIONS:
            out.append((lastmod or "", loc, parts[3]))
    out.sort(reverse=True)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    n, files = 0, []
    with open(index, "w", encoding="utf-8") as fh:
        for lastmod, loc, section in _urls():
            dest = out_dir / "pages" / (loc.split("/", 3)[3].replace("/", "__") + ".html")
            if not dest.exists():
                try:
                    http.download(loc, dest)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            html = dest.read_text(encoding="utf-8", errors="replace")
            pdfs = [h for h in dict.fromkeys(PDF.findall(html)) if "/media/" in h.lower()]
            saved_pdf = None
            if pdfs:  # most pages are thin wrappers: the full text is the first linked PDF
                url = pdfs[0] if pdfs[0].startswith("http") else BASE + pdfs[0]
                pdest = out_dir / "pdf" / (dest.stem + ".pdf")
                if not pdest.exists():
                    try:
                        http.download(url, pdest)
                    except http.FetchError as e:
                        if e.status not in (403, 404):
                            raise
                if pdest.exists():
                    saved_pdf = pdest.name
                    files.append(str(pdest))
            fh.write(
                json.dumps({"url": loc, "section": section, "lastmod": lastmod, "file": dest.name, "pdf": saved_pdf, "pdf_links": pdfs[:5]})
                + "\n"
            )
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                break
    return {"files": [str(index)] + files, "records": n, "notes": "pages selected by sitemap section"}
