"""Fetch dallas-fed-international-house-price-database: quarterly real and nominal house price indexes for about 25 economies since 1975.

The Dallas Fed page links the current quarterly vintage (hpYYQQ.xlsx: nominal and real house prices, per-capita income, PCE
deflator) and the technical appendix (hptaYYQQ.xlsx). Older vintages stay listed on the same page. The fetcher scrapes the page
for those links, so new quarters are picked up automatically.
  limit=N    -> sample mode: the newest vintage that downloads (data workbook plus technical appendices tried on the way); N is unused
  limit=None -> every listed vintage of both workbooks, resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.dallasfed.org/research/international/houseprice"
HOST = "https://www.dallasfed.org"


def links():
    html = http.get_text(PAGE, timeout=60)
    found = re.findall(r'href="(/[~-]/media/documents/research/international/houseprice/(?:hp|hpta)\d{4}\.xlsx)"', html, re.I)
    seen, out = set(), []
    for h in found:
        if h not in seen:
            seen.add(h)
            out.append(HOST + h)
    if not out:
        raise http.FetchError("no house price workbook links found on %s" % PAGE, None, PAGE)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = sorted(links(), key=lambda u: re.search(r"(\d{4})\.xlsx", u).group(1), reverse=True)
    files, skipped, got_data = [], [], 0
    for u in urls:
        name = u.rsplit("/", 1)[1]
        is_data = not name.startswith("hpta")
        if limit is not None and got_data >= 1 and is_data:
            break
        dest = out_dir / name
        if not dest.exists():
            try:
                http.download(u, dest, timeout=120)
            except http.FetchError as e:
                if e.status == 404:  # some newest links on the page are listed before the file is published
                    skipped.append(name)
                    continue
                raise
        files.append(str(dest))
        got_data += 1 if is_data else 0
    if not files:
        raise http.FetchError("every listed workbook returned 404", 404, PAGE)
    return {
        "files": files,
        "records": len(files),
        "notes": "%d workbooks (xlsx; parse later); 404 on listed links: %s" % (len(files), ", ".join(skipped) or "none"),
    }
