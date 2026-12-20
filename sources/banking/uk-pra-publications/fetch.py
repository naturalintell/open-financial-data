"""Fetch uk-pra-publications: Prudential Regulation Authority publications on bankofengland.co.uk.

The PRA is part of the Bank of England. Its consultation papers, policy statements, supervisory statements,
Dear CEO letters, approach documents and statistical releases are HTML pages under /prudential-regulation/
with the full text in linked PDFs (/-/media/boe/files/prudential-regulation/...).

  1. read the site sitemap (robots.txt: https://www.bankofengland.co.uk/_api/sitemap/getsitemap)
  2. keep /prudential-regulation/ URLs
  3. save each page's HTML and download the PDFs linked from it (resumable)

  limit=N    -> sample mode: the N newest pages (by lastmod) and their PDFs
  limit=None -> every page and PDF
"""

import json
import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

SITEMAP = "https://www.bankofengland.co.uk/_api/sitemap/getsitemap"
BASE = "https://www.bankofengland.co.uk"
URL_RE = re.compile(r"<url><loc>([^<]+)</loc><lastmod>([^<]*)</lastmod>")
PDF_RE = re.compile(r'href="([^"]*/-/media/boe/files/prudential-regulation/[^"]+\.pdf)"', re.I)
MAX_PDFS_PER_PAGE = 60  # some policy statements carry hundreds of annex PDFs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    xml = http.get_text(SITEMAP, timeout=180)
    rows = [(u, m) for u, m in URL_RE.findall(xml) if "/prudential-regulation/" in u]
    rows.sort(key=lambda r: r[1], reverse=True)
    index = out_dir / "pages.jsonl"
    files, n, pdfs, errors = [str(index)], 0, 0, 0
    with open(index, "w", encoding="utf-8") as fh:
        for url, lastmod in rows:
            if limit is not None and n >= limit:
                break
            slug = url.split("/prudential-regulation/", 1)[1].strip("/").replace("/", "__") or "root"
            page = out_dir / "html" / (slug + ".html")
            try:
                if not page.exists():
                    html = http.get_text(url)
                    page.write_text(html, encoding="utf-8")
                else:
                    html = page.read_text(encoding="utf-8")
            except Exception:
                errors += 1
                continue
            files.append(str(page))
            links = []
            for href in dict.fromkeys(PDF_RE.findall(html)):
                links.append(urljoin(BASE, href))
            for link in links[:MAX_PDFS_PER_PAGE]:
                dest = out_dir / "pdf" / link.split("/files/prudential-regulation/", 1)[1].replace("/", "__")
                if dest.exists() and dest.stat().st_size > 0:
                    continue
                try:
                    http.download(link, str(dest), max_bytes=60_000_000)
                    files.append(str(dest))
                    pdfs += 1
                except Exception:
                    errors += 1
            fh.write(json.dumps({"url": url, "lastmod": lastmod, "pdf_links": len(links)}) + "\n")
            n += 1
    return {"files": files, "records": n, "notes": "%d PRA pages in the sitemap; %d PDFs fetched; %d errors" % (len(rows), pdfs, errors)}
