"""Fetch damodaran-datasets: Aswath Damodaran's annual industry and country datasets (NYU Stern).

datacurrent.html lists ~250 current spreadsheets (xls/xlsx under /~adamodar/pc/datasets/) of industry
averages: betas, multiples (PE, EV/EBITDA, PS), margins, ROIC, cost of capital, debt ratios, dividend and
buyback yields, working capital, tax rates, capex, growth, and country risk premiums, for the US, Europe,
Japan, China, India, emerging markets and global samples. A few linked .htm tables are included as well.
The archive (dataarchived.html, ~1,960 older files) is listed but NOT fetched by default.

fetch(out_dir, limit=None)
  limit=N    -> first N files from datacurrent.html
  limit=None -> every file on datacurrent.html (skips files already on disk)
"""

import html
import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

BASE = "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/"
CURRENT = BASE + "datacurrent.html"
LINK = re.compile(r'href="([^"#]+\.(?:xlsx?|csv|zip|htm|html))"', re.I)
SKIP = (
    "home.htm",
    "datacurrent",
    "dataarchived",
    "data.html",
    "spreadsh",
    "datahistory",
    "databreakdown",
    "biomission",
    "writing",
    "tools",
    "teaching",
    "SpryAssets",
)


def list_files(page=CURRENT):
    h = http.get_text(page)
    seen, out = set(), []
    for m in LINK.finditer(h):
        u = urljoin(page, html.unescape(m.group(1)))
        if "stern.nyu.edu" not in u or any(s in u for s in SKIP) or u in seen:
            continue
        seen.add(u)
        out.append(u)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = list_files()
    files, total = [], 0
    for u in urls[: limit if limit else None]:
        dest = out_dir / re.sub(r"[^A-Za-z0-9._-]+", "_", u.split("~adamodar/")[1])
        if not dest.exists():
            try:
                http.download(u, dest)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d of %d linked files, %d bytes" % (len(files), len(urls), total)}
