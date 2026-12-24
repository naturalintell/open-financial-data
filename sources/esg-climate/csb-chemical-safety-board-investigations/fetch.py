"""Fetch csb-chemical-safety-board-investigations: US Chemical Safety and Hazard Investigation Board investigations.

csb.gov lists completed investigations 7 per page (?pg=N, 21 pages, about 135 investigations since 1998). Each
investigation page has the summary and links to the final report, appendices, updates and case studies as PDFs under
/assets/1/. The fetcher saves every investigation page (HTML) and its report PDFs. Recommendation status-change PDFs
(/assets/recommendation/) are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N investigations; each PDF is cut at 1 MB
  limit=None -> all investigations and complete PDFs (resumable: existing files are skipped)
"""

import re
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

BASE = "https://www.csb.gov"
LIST = BASE + "/investigations/completed-investigations/?pg=%d"


def _slugs(limit):
    seen, page = [], 1
    while True:
        html = http.get_text(LIST % page)
        found = [s for s in re.findall(r'<a[^>]+href="(/[^"]+)"[^>]*>\s*full Investigation details', html) if s not in seen]
        if not found:
            return seen
        seen += found
        if limit is not None and len(seen) >= limit:
            return seen[:limit]
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, pdfs = [], 0
    slugs = _slugs(limit)
    for slug in slugs:
        name = slug.strip("/")
        page = out_dir / "pages" / (name + ".html")
        page.parent.mkdir(exist_ok=True)
        if not page.exists():
            page.write_text(http.get_text(BASE + slug), encoding="utf-8")
        files.append(str(page))
        html = page.read_text(encoding="utf-8")
        for href in sorted(set(re.findall(r'href="(/assets/1/[^"]+\.pdf)[^"]*"', html))):
            dest = out_dir / "pdf" / name / unquote(Path(href).name)
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                http.download(BASE + quote(href, safe="/%"), dest, max_bytes=1_000_000 if limit is not None else None)  # some names have spaces
            except http.FetchError as e:
                if e.status in (403, 404):  # a few pages link PDFs that are gone
                    continue
                raise
            files.append(str(dest))
            pdfs += 1
    return {"files": files[:20], "records": len(slugs), "notes": "%d investigation pages, %d PDFs fetched this run" % (len(slugs), pdfs)}
