"""Fetch uk-fos-half-yearly-complaints-data: Financial Ombudsman Service firm-level complaints data.

fetch(out_dir, limit=None):
  limit=N    -> sample: the N most recent publication pages (HTML table) and their xlsx attachments
  limit=None -> every half-yearly, quarterly and annual data page that exists (2019 on), with attachments; resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.financial-ombudsman.org.uk/"
INSIGHT = BASE + "businesses/resolving-complaint/our-insight/"
FILE_PAT = re.compile(r'href="(files/\d+/[^"]+\.(?:xlsx|csv))"')


def candidate_slugs():
    """Newest first. Pages that do not exist return 404 and are skipped."""
    slugs = []
    for y in range(2026, 2018, -1):
        for h in (2, 1):
            slugs.append("half-yearly-complaints-data-h%d-%d" % (h, y))
    for y in range(2026, 2021, -1):
        for q in (4, 3, 2, 1):
            slugs.append("quarterly-complaints-data-q%d-%d-%02d" % (q, y, (y + 1) % 100))
            slugs.append("quarterly-complaints-data-q%d-%d-%02d" % (q, y - 1, y % 100))
    for y in range(2025, 2018, -1):
        slugs.append("annual-complaints-data-insight-%d-%02d" % (y, (y + 1) % 100))
    return list(dict.fromkeys(slugs))  # the two year orderings generate some slugs twice


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, pages = [], 0
    for slug in candidate_slugs():
        if limit and pages >= limit:
            break
        dest = out_dir / (slug + ".html")
        if dest.exists():
            html = dest.read_text(encoding="utf-8", errors="replace")
        else:
            try:
                html = http.get_text(INSIGHT + slug)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            dest.write_text(html, encoding="utf-8")
        pages += 1
        files.append(str(dest))
        for rel in sorted(set(FILE_PAT.findall(html))):
            att = out_dir / (slug + "__" + rel.rsplit("/", 1)[1])
            if not att.exists():
                try:
                    http.download(BASE + rel, att)
                except http.FetchError:
                    continue
            files.append(str(att))
    return {"files": files, "records": pages, "notes": "%d publication pages with attachments" % pages}
