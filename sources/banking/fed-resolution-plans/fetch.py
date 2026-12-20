"""Fetch fed-resolution-plans: public sections of Dodd-Frank section 165(d) resolution plans ("living wills") and
Board/FDIC feedback letters, as published by the Federal Reserve Board.

The "Resolution Plans" search page (supervisionreg/resolution-plans-search.htm) lists ~800 PDFs under
/supervisionreg/resolution-plans/: each large US and foreign bank's public plan (strategic analysis, material entities,
core business lines, funding and liquidity, derivatives and trading, interconnections, governance, 2012 to present) and
the agencies' guidance/feedback letters. File names carry the filer, filing group and date (e.g. jpmorgan-chase-1g-20250701.pdf).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest PDFs by the date in the file name
  limit=None -> every PDF linked from the search page (resumable)
"""

import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

BASE = "https://www.federalreserve.gov"
PAGE = BASE + "/supervisionreg/resolution-plans-search.htm"


def _date(u):
    m = re.search(r"(20\d{6}|19\d{6})", u)
    return m.group(1) if m else "0"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    page = out_dir / "resolution-plans-search.htm"
    page.write_text(html, encoding="utf-8")
    urls = []
    for h in re.findall(r'href="([^"#]+\.pdf)"', html, re.I):
        u = urljoin(PAGE, h)
        # 2017+ plans live under /supervisionreg/, 2012-2016 plans under /bankinforeg/; both are linked from this page
        if ("/supervisionreg/resolution-plans/" in u or "/bankinforeg/resolution-plans/" in u) and u not in urls:
            urls.append(u)
    urls.sort(key=_date, reverse=True)
    if limit is not None:
        urls = urls[:limit]
    files, n = [str(page)], 0
    for u in urls:
        dest = out_dir / "pdf" / u.rsplit("/", 1)[-1]
        if not dest.exists():
            try:
                http.download(u, dest, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {
        "files": files,
        "records": n,
        "notes": "%d PDFs listed on the search page" % len(urls) if limit is None else "sample: %d newest PDFs" % n,
    }
