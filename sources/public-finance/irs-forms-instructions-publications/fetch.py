"""Fetch irs-forms-instructions-publications: IRS tax forms, instructions and publications, current and prior years (PDF).

Discovery: the IRS Drupal sitemap (https://www.irs.gov/sitemap.xml?page=1..N) lists
  https://www.irs.gov/pub/irs-pdf/<f|i|p|n><number>.pdf        current forms (f), instructions (i), publications (p), notices (n)
  https://www.irs.gov/pub/irs-prior/<f|i|p><number>--<year>.pdf  prior-year editions back to the 1970s
Content:   the PDFs themselves (original bytes; text extraction is a later stage).

fetch(out_dir, limit=None)
  limit=N    -> the first N current PDFs (name order), written to current/, plus nothing from prior/
  limit=None -> current/ then prior/ (about 27.6k PDFs, resumable: existing files are skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://www.irs.gov/sitemap.xml"
URL = re.compile(r"<url>\s*<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]*)</lastmod>)?", re.S)


def pdf_urls():
    idx = http.get_text(SITEMAP)
    cur, prior = {}, {}
    for p in re.findall(r"<loc>([^<]+)</loc>", idx):
        p = p.replace("&amp;", "&")
        if "sitemap.xml?page=" not in p:
            continue
        for loc, lastmod in URL.findall(http.get_text(p)):
            if "/pub/irs-pdf/" in loc and loc.endswith(".pdf"):
                cur[loc] = lastmod
            elif "/pub/irs-prior/" in loc and loc.endswith(".pdf"):
                prior[loc] = lastmod
    return sorted(cur.items()), sorted(prior.items())


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    cur, prior = pdf_urls()
    manifest = [{"url": u, "lastmod": m, "set": "current"} for u, m in cur] + [{"url": u, "lastmod": m, "set": "prior"} for u, m in prior]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in manifest), encoding="utf-8")
    todo = [(r["url"], r["set"]) for r in manifest]
    if limit is not None:
        todo = [t for t in todo if t[1] == "current"][:limit]
    files, n = [], 0
    for url, group in todo:
        dest = out_dir / ("current" if group == "current" else "prior") / url.rsplit("/", 1)[-1]
        if not dest.exists():
            try:
                http.download(url, dest, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):  # retired or blocked file: skip
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {
        "files": files[:20],
        "records": n,
        "notes": "%d PDFs fetched; sitemap lists %d current and %d prior-year PDFs" % (n, len(cur), len(prior)),
    }
