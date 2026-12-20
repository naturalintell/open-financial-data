"""Fetch us-regional-fed-indicator-files: macro indicator files published by individual Federal Reserve Banks.

For each indicator page below the fetcher scrapes the data-file links (csv, xls, xlsx, zip, txt) and downloads them:
  Atlanta Fed   GDPNow tracking data and release dates
  New York Fed  Empire State Manufacturing Survey (seasonally adjusted and not, diffusion and all series), Underlying Inflation Gauge
  Cleveland Fed Median and trimmed-mean CPI, inflation expectations
  Dallas Fed    Trimmed-mean PCE inflation
  San Francisco Fed  Daily News Sentiment Index
  Chicago Fed   National Activity Index (direct file URLs; the page is script-rendered)
Query strings (cache hashes) are dropped from file URLs.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files found
  limit=None -> every file from every page, resumable (files are re-downloaded only if missing)
"""

import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

from ofd import http

PAGES = [
    ("atlantafed", "https://www.atlantafed.org/cqer/research/gdpnow"),
    ("nyfed-empire", "https://www.newyorkfed.org/survey/empire/empiresurvey_overview"),
    ("nyfed-uig", "https://www.newyorkfed.org/research/policy/underlying-inflation-gauge"),
    ("clevelandfed-median-cpi", "https://www.clevelandfed.org/indicators-and-data/median-cpi"),
    ("clevelandfed-inflation-expectations", "https://www.clevelandfed.org/indicators-and-data/inflation-expectations"),
    ("dallasfed-trimmed-mean", "https://www.dallasfed.org/research/pce"),
    ("sffed-news-sentiment", "https://www.frbsf.org/research-and-insights/data-and-indicators/daily-news-sentiment-index/"),
]
DIRECT = [
    ("chicagofed-cfnai", "https://www.chicagofed.org/-/media/publications/cfnai/cfnai-data-series-xlsx.xlsx"),
    ("chicagofed-cfnai", "https://www.chicagofed.org/-/media/publications/cfnai/cfnai-data-series-csv.csv"),
]
LINK = re.compile(r'href="([^"]+\.(?:csv|xlsx|xls|zip|txt))(?:\?[^"]*)?"', re.I)
SKIP = ("replication_code", "-pdf")


def discover():
    for name, page in PAGES:
        try:
            html = http.get_text(page, retries=1)
        except http.FetchError:
            continue
        seen = set()
        for href in LINK.findall(html):
            url = urljoin(page, href.replace("&amp;", "&").replace("/~/media", "/-/media"))
            if urlparse(url).hostname.split(".")[-2:] != urlparse(page).hostname.split(".")[-2:] and "frbatlanta" not in url:
                continue
            if url in seen or any(s in url for s in SKIP) or "frbatlanta.org" in url:
                continue
            seen.add(url)
            yield name, url
    for name, url in DIRECT:
        yield name, url


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name, url in discover():
        if limit is not None and len(files) >= limit:
            break
        dest = out_dir / name / url.rsplit("/", 1)[1]
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %.1f MB" % (len(files), total / 1e6)}
