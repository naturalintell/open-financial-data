"""Fetch dol-eta-ui-data-downloads: Department of Labor ETA unemployment insurance data downloads.

https://oui.doleta.gov/unemploy/DataDownloads.asp lists ~60 CSVs: weekly claims by state (ar539), claims and
extended benefits reports (ar207, ar218, ar227, ar5159, ar5130, ar2112, ...), trust fund solvency, recipiency and
financial data. The page is scraped so that new files are picked up.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files listed (ar539.csv, the headline weekly claims file, is forced in first;
                files over 20 MB are cut at 2 MB with a Range request)
  limit=None -> every CSV on the page, resumable
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://oui.doleta.gov/unemploy/DataDownloads.asp"
HOST = "https://oui.doleta.gov"


def csv_urls():
    html = http.get_text(PAGE)
    urls = []
    for href in re.findall(r'href="([^"]+\.csv)"', html, re.I):
        url = href if href.startswith("http") else HOST + href
        if url not in urls:
            urls.append(url)
    return urls


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = csv_urls()
    if limit is not None:
        head = [u for u in urls if u.endswith("/ar539.csv")]
        urls = (head + [u for u in urls if u not in head])[:limit]
    files, rows = [], 0
    for u in urls:
        dest = out_dir / u.rsplit("/", 1)[1]
        if not dest.exists():
            http.download(u, dest, max_bytes=2_000_000 if limit is not None else None)
        files.append(str(dest))
        rows += sum(1 for _ in open(dest, "rb"))
    return {"files": files, "records": rows, "notes": "%d csv files from DataDownloads.asp" % len(files)}
