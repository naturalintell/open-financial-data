"""Fetch fsb-publications-and-reports: Financial Stability Board publications (reports to the G20, policy documents,
peer reviews, consultation documents, progress reports, work programmes, speeches) as the PDFs linked from FSB pages.

  Sitemap  https://www.fsb.org/sitemap.xml  -> ~930 pages of the form /YYYY/MM/<slug>/
  Page     lists /wp-content/uploads/<file>.pdf  (robots.txt only disallows wp-admin and /wp-json/metrics/)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: PDFs of the first N dated pages that link any
  limit=None -> every dated page and PDF, resumable (existing files skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.fsb.org/sitemap.xml"
PAGE_RE = re.compile(r"^https://www\.fsb\.org/\d{4}/\d{2}/[^/]+/?$")
PDF_RE = re.compile(r'href="((?:https://www\.fsb\.org)?/(?:wp-content/)?uploads/[^"#?]+\.pdf)"', re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    pages = [u for u in re.findall(r"<loc>([^<]+)</loc>", http.get_text(SITEMAP, timeout=60)) if PAGE_RE.match(u)]
    files, n, nbytes, failed, seen = [], 0, 0, 0, set()
    meta = open(out_dir / "pages.jsonl", "a", encoding="utf-8")
    for u in pages:
        if limit is not None and n >= limit:
            break
        try:
            html = http.get_text(u, timeout=60)
        except http.FetchError:
            failed += 1
            continue
        links = []
        for h in PDF_RE.findall(html):
            h = h if h.startswith("http") else "https://www.fsb.org" + h
            if h not in seen:
                seen.add(h)
                links.append(h)
        meta.write(json.dumps({"page": u, "pdfs": links}) + "\n")
        for h in links:
            dest = out_dir / "pdf" / h.split("/uploads/", 1)[1]  # keep year/month so same-named files do not collide
            try:
                if not dest.exists():
                    http.download(h, dest, max_bytes=15_000_000 if limit is not None else None)
                n += 1
                nbytes += dest.stat().st_size
                if len(files) < 25:
                    files.append(str(dest))
            except http.FetchError:
                failed += 1
            if limit is not None and n >= limit:
                break
    meta.close()
    return {"files": files, "records": n, "notes": "%d PDFs, %.1f MB, %d failures" % (n, nbytes / 1e6, failed)}
