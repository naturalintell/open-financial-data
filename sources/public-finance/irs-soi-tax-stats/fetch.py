"""Fetch irs-soi-tax-stats: IRS Statistics of Income data tables, extracts and publications.

irs.gov does not offer a directory listing of /pub/irs-soi/ (403), so this crawls the SOI landing
page https://www.irs.gov/statistics and every English page under /statistics/soi-tax-stats-*
breadth-first, collecting links to files under /pub/irs-soi/ (csv, xls, xlsx, zip, pdf, txt, doc).
That covers ZIP-code and county data, individual and corporation tables, exempt-organisation
extracts, estate/gift, international, historical tables and the IRS Data Book.

  limit=N    -> sample mode: crawl until N file links are found, then download those N files
  limit=None -> crawl up to MAX_PAGES pages and download every file found (resumable: existing
                files are skipped; a crawl manifest is written to manifest.json)
"""

import json
import re
from collections import deque
from pathlib import Path

from ofd import http

BASE = "https://www.irs.gov"
START = BASE + "/statistics"
PAGE_RE = re.compile(r'href="(/statistics/soi-tax-stats[^"#?]*)"')
FILE_RE = re.compile(r'href="(?:https://www\.irs\.gov)?(/pub/irs-soi/[^"#?]+\.(?:csv|xlsx?|zip|pdf|txt|docx?|xml))"', re.I)
MAX_PAGES = 1500


def crawl(limit=None):
    seen, queue, files = {START}, deque([START]), {}
    pages = 0
    while queue and pages < MAX_PAGES:
        url = queue.popleft()
        try:
            html = http.get_text(url, retries=2)
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        pages += 1
        for f in FILE_RE.findall(html):
            files.setdefault(BASE + f, url)
        for p in PAGE_RE.findall(html):
            u = BASE + p
            if u not in seen:
                seen.add(u)
                queue.append(u)
        if limit is not None and len(files) >= limit:
            break
    return files, pages


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    found, pages = crawl(limit)
    urls = sorted(found)
    if limit is not None:
        urls = urls[:limit]
    out, nbytes = [], 0
    for u in urls:
        dest = out_dir / "files" / u.rsplit("/", 1)[1]
        if not dest.exists():
            try:
                nbytes += http.download(u, dest, retries=2, resume=False)["bytes"]
            except http.FetchError as e:
                if e.status != 404:  # pages sometimes link retired files
                    raise
                continue
        out.append(str(dest))
    (out_dir / "manifest.json").write_text(json.dumps({u: found[u] for u in urls}, indent=1))
    return {
        "files": out,
        "records": len(out),
        "notes": "crawled %d pages, %d files linked, %d downloaded (%d new bytes)" % (pages, len(found), len(out), nbytes),
    }
