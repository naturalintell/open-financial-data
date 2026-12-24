"""Fetch fdic-oig-reports: FDIC Office of Inspector General reports, 1990s-present.

fdicoig.gov lists ~435 items under /reports-publications/all (paged, 10 per page, ?page=0..N): material loss reviews and
failed-bank reviews (why a specific bank failed, supervisory history, what examiners missed), audits and evaluations of
FDIC supervision and resolution programmes, semiannual reports to Congress, and other reports. Each item page links the
report PDF under /sites/default/files/reports/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest items (first listing page(s)) with their PDFs
  limit=None -> every listing page, every item page and PDF (resumable)
"""

import hashlib
import re
from pathlib import Path
from urllib.parse import unquote, urljoin

from ofd import http

BASE = "https://www.fdicoig.gov"
LIST = BASE + "/reports-publications/all"


def _short(name, limit=200):
    """File names over `limit` bytes (the file system allows 255) keep their start and a hash of the whole."""
    if len(name.encode("utf-8")) <= limit:
        return name
    return name[:150].rstrip() + "-" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:10] + Path(name).suffix


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    (out_dir / "items").mkdir(exist_ok=True)
    files, n_items, n_pdf, page, seen = [], 0, 0, 0, set()
    while True:
        html = http.get_text(LIST, params={"page": page})
        items = []
        for h in re.findall(r'href="(/reports-publications/[a-z-]+/[^"#?]+)"', html):
            if h not in items and h not in seen and not h.startswith(("/reports-publications/all", "/reports-publications/archived")):
                items.append(h)
        if not items:
            break
        for h in items:
            seen.add(h)
            try:
                detail = http.get_text(BASE + h)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
            slug = h.strip("/").replace("/", "__")
            ip = out_dir / "items" / (slug + ".html")
            ip.write_text(detail, encoding="utf-8")
            files.append(str(ip))
            n_items += 1
            for p in re.findall(r'href="([^"]+\.pdf)"', detail, re.I):
                if "/files/reports/" not in p:
                    continue
                u = urljoin(BASE, p)
                dest = out_dir / "pdf" / _short(slug + "__" + unquote(u.rsplit("/", 1)[-1]).replace("/", "_"))
                if not dest.exists():
                    try:
                        http.download(u, dest, retries=2)
                    except http.FetchError as e:
                        if e.status in (403, 404):
                            continue
                        raise
                files.append(str(dest))
                n_pdf += 1
            if limit is not None and n_items >= limit:
                return {"files": files, "records": n_items, "notes": "sample: %d items, %d PDFs" % (n_items, n_pdf)}
        page += 1
    return {"files": files, "records": n_items, "notes": "%d items on %d listing pages, %d PDFs" % (n_items, page, n_pdf)}
