"""Fetch shiller-us-market-data: Robert Shiller's long-run US stock, bond, earnings, CPI and CAPE series (1871 onwards).

Current files are linked as plain static downloads from https://shillerdata.com/ (no form needed; the link is read from the page):
  ie_data.xls      monthly S&P composite price, dividends, earnings, CPI, long rate, real series, CAPE since 1871 (kept up to date)
  Fig3-1 (1).xls   US home price series since 1890
Fallback / extra, frozen since 2023 on Yale's server (http only):
  http://www.econ.yale.edu/~shiller/data/ie_data.xls (old copy) and chapt26.xlsx (annual data behind Irrational Exuberance ch. 26)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files
  limit=None -> both files
"""

import re
from pathlib import Path
from urllib.parse import unquote

from ofd import http

PAGE = "https://shillerdata.com/"
YALE = "http://www.econ.yale.edu/~shiller/data/"
LINK = re.compile(r'href="((?:https:)?//img1\.wsimg\.com/blobby/[^"?]+\.xlsx?)', re.I)


def discover():
    """(filename, url) pairs: files linked from shillerdata.com first, then the frozen Yale files."""
    out = []
    try:
        for href in LINK.findall(http.get_text(PAGE, retries=1)):
            url = "https:" + href if href.startswith("//") else href
            name = unquote(url.rsplit("/", 1)[1]).replace(" (1)", "")
            if name not in [n for n, _ in out]:
                out.append((name, url))
    except http.FetchError:
        pass
    if not any(n == "ie_data.xls" for n, _ in out):
        out.append(("ie_data.xls", YALE + "ie_data.xls"))
    out.append(("chapt26.xlsx", YALE + "chapt26.xlsx"))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = discover()
    if limit is not None:
        todo = todo[:limit]
    files, total = [], 0
    for name, url in todo:
        dest = out_dir / name
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d workbooks, %.1f MB" % (len(files), total / 1e6)}
