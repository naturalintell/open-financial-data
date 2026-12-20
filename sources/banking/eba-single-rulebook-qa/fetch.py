"""Fetch eba-single-rulebook-qa: the EBA Single Rulebook Q&A (about 4,500 questions with EBA answers).

The Q&A tool is the EBA's authoritative interpretation of the EU banking rulebook (CRR/CRD, BRRD, PSD2, MiFID prudential,
AML, EMIR, supervisory reporting ITS, ...): each Q&A carries the legal act and article, the question, the EBA answer,
status (final, rejected, under review) and dates. /single-rule-book-qa/all lists 20 per page (?page=0..N); each item is at
/single-rule-book-qa/qna/view/publicId/<year>_<number>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest Q&A item pages
  limit=None -> every listing page and every Q&A page (resumable: existing pages skipped)
"""

import re
import time
from pathlib import Path

from ofd import http

BASE = "https://www.eba.europa.eu"
LIST = BASE + "/single-rule-book-qa/all"


ID_RE = r"/single-rule-book-qa/qna/view/publicId/(\d{4}_\d+)"


def _listing(page, tries=4):
    """One listing page; the Drupal view intermittently renders empty, so retry with backoff before giving up."""
    html = ""
    for k in range(tries):
        html = http.get_text(LIST, params={"page": page})
        if re.search(ID_RE, html):
            return html
        time.sleep(5 * (k + 1))
    return html


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "qna").mkdir(parents=True, exist_ok=True)
    first = _listing(0)
    if not re.search(ID_RE, first):
        raise RuntimeError(
            "EBA Q&A listing returned no results (the Drupal view was empty; it worked earlier on 2026-12-11 and "
            "individual Q&A pages still load). Re-run later; item ids are <year>_<n> if a fallback walk is needed."
        )
    files, n, page = [], 0, 0
    while True:
        html = first if page == 0 else _listing(page)
        ids = []
        for i in re.findall(ID_RE, html):
            if i not in ids:
                ids.append(i)
        if not ids:
            break
        for i in ids:
            dest = out_dir / "qna" / (i + ".html")
            if not dest.exists():
                try:
                    http.download("%s/single-rule-book-qa/qna/view/publicId/%s" % (BASE, i), dest, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample: %d Q&A pages from %d listing page(s)" % (n, page + 1)}
        page += 1
    return {"files": files, "records": n, "notes": "%d Q&A pages over %d listing pages" % (n, page)}
