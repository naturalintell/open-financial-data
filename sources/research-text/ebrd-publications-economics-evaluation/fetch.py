"""Fetch ebrd-publications-economics-evaluation: European Bank for Reconstruction and Development publications: Transition
Report (and country assessments), Regional Economic Prospects, EBRD working papers and policy briefs, Law in Transition,
sector and strategy papers, evaluation (EvD) reports, annual and financial reports.

  Sitemap  https://www.ebrd.com/content/ebrd_dxp/uk.sitemap.publications-sitemap.xml   (~490 page URLs)
  Pages    https://www.ebrd.com/home/news-and-events/publications/...html   link PDFs under /content/dam/ebrd_dxp/assets/pdfs/
  robots.txt: Allow: /

fetch(out_dir, limit=None)
  limit=N    -> sample mode: PDFs of the first N sitemap pages that link any (each PDF capped at 15 MB)
  limit=None -> every publication page and every linked PDF; resumable (existing files skipped)
"""

import json
import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://www.ebrd.com"
SITEMAP = BASE + "/content/ebrd_dxp/uk.sitemap.publications-sitemap.xml"
PDF_RE = re.compile(r'href="((?:https://www\.ebrd\.com)?/content/dam/ebrd_dxp/assets/pdfs/[^"#?]+\.pdf)"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    pages = [u for u in re.findall(r"<loc>([^<]+)</loc>", http.get_text(SITEMAP, timeout=60)) if u.endswith(".html")]
    files, n, nbytes, failed, n_pages = [], 0, 0, 0, 0
    seen = set()
    meta = open(out_dir / "pages.jsonl", "a", encoding="utf-8")
    for u in pages:
        if limit is not None and n >= limit:
            break
        try:
            html = http.get_text(urllib.parse.quote(u, safe=":/%?=&"), timeout=60)
        except http.FetchError:
            failed += 1
            continue
        n_pages += 1
        links = []
        for h in PDF_RE.findall(html):
            h = h if h.startswith("http") else BASE + h
            if h not in seen:
                seen.add(h)
                links.append(h)
        meta.write(json.dumps({"page": u, "pdfs": links}) + "\n")
        for h in links:
            dest = out_dir / "pdf" / h.split("/assets/pdfs/", 1)[1]
            try:
                if not dest.exists():
                    http.download(urllib.parse.quote(h, safe=":/%?=&"), dest, max_bytes=15_000_000 if limit is not None else None)
                n += 1
                nbytes += dest.stat().st_size
                if len(files) < 25:
                    files.append(str(dest))
            except http.FetchError:
                failed += 1
            if limit is not None and n >= limit:
                break
    meta.close()
    return {"files": files, "records": n, "notes": "%d pages read, %d PDFs, %.1f MB, %d failures" % (n_pages, n, nbytes / 1e6, failed)}
