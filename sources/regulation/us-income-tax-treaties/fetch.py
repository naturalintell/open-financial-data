"""Fetch us-income-tax-treaties: texts, protocols, technical explanations and exchanges of notes of US income tax treaties.

Discovery: IRS 'United States Income Tax Treaties - A to Z' page lists one page per treaty partner
  (https://www.irs.gov/businesses/international-businesses/<country>-tax-treaty-documents).
Each partner page links the official PDFs hosted by Treasury (home.treasury.gov/system/files/131/...):
  Income Tax Treaty, Technical Explanation, Protocol(s), Exchange of Notes.

fetch(out_dir, limit=None)
  limit=N    -> the first N partner pages (A-Z order) with all their PDFs
  limit=None -> all treaty partners (about 69 pages, about 250 PDFs)
"""

import json
import re
from pathlib import Path

from ofd import http

AZ = "https://www.irs.gov/businesses/international-businesses/united-states-income-tax-treaties-a-to-z"
PARTNER = re.compile(r'href="((?:https://www\.irs\.gov)?/businesses/international-businesses/[a-z0-9-]+-tax-treaty-documents)"')
LINK = re.compile(r'<a[^>]+href="([^"]+\.pdf)"[^>]*>(.*?)</a>', re.S)


def partners():
    html = http.get_text(AZ)
    seen, out = set(), []
    for u in PARTNER.findall(html):
        u = u if u.startswith("http") else "https://www.irs.gov" + u
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    pages = partners()
    todo = pages if limit is None else pages[:limit]
    rows, files = [], []
    for page in todo:
        slug = page.rsplit("/", 1)[-1].replace("-tax-treaty-documents", "")
        html = http.get_text(page)
        a, b = html.find("<main"), html.rfind("</main>")
        main = html[a:b] if a != -1 else html
        for href, label in LINK.findall(main):
            if not href.startswith("http"):
                href = "https://www.irs.gov" + href
            label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", label)).strip()
            dest = out_dir / "pdf" / slug / href.rsplit("/", 1)[-1]
            if not dest.exists():
                try:
                    http.download(href, dest, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            rows.append({"partner": slug, "label": label, "pdf_url": href, "file": str(dest.relative_to(out_dir)), "page": page})
            files.append(str(dest))
    (out_dir / "treaty_documents.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return {
        "files": files[:20],
        "records": len(rows),
        "notes": "%d PDFs from %d of %d treaty partner pages" % (len(rows), len(todo), len(pages)),
    }
