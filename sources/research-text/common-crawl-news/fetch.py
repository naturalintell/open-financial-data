"""Fetch common-crawl-news: Common Crawl CC-NEWS, a continuous crawl of news articles (WARC), 2016-08 to present.

Layout (official, open on AWS S3 / https://data.commoncrawl.org, no key):
  crawl-data/CC-NEWS/<yyyy>/<mm>/warc.paths.gz     list of WARC files for the month (one ~1.07 GB .warc.gz per ~3 hours)
  crawl-data/CC-NEWS/<yyyy>/<mm>/CC-NEWS-<ts>-<n>.warc.gz
Each WARC holds ~500-800 HTTP responses of news pages (HTML) from news sites worldwide, one gzip member per record.
No finance filter exists upstream: select financial news by domain (reuters.com, ft.com, bloomberg.com, wsj.com,
cnbc.com, marketwatch.com, ... ) or by classifier after download. Tools: warcio, news-please / cc-net style extractors.

fetch(out_dir, limit=None)
  limit=N  -> sample: the first 12 MB of ONE WARC file (a range request; gzip members are independent, so a
              truncated file is valid up to the cut), plus the month's warc.paths.gz. N = number of WARC files (1 default).
  limit=None -> every WARC of every month 2016-08..today, resumable (existing files skipped); ~55 TB.
Be polite: Common Crawl asks for few parallel connections and answers 503 SlowDown when over limit; the helper retries.
"""

import datetime as dt
import gzip
from pathlib import Path

from ofd import http

BASE = "https://data.commoncrawl.org/"
FIRST = (2016, 8)


def _months():
    today = dt.date.today()
    y, m = FIRST
    while (y, m) <= (today.year, today.month):
        yield y, m
        m += 1
        if m > 12:
            y, m = y + 1, 1


def _paths(y, m):
    try:
        raw = http.get("%scrawl-data/CC-NEWS/%04d/%02d/warc.paths.gz" % (BASE, y, m), retries=6).content
    except http.FetchError as e:
        if e.status in (403, 404):
            return []
        raise
    return gzip.decompress(raw).decode().split()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    files = []
    months = list(_months())
    if limit is not None:
        months = [(2024, 1)]
    for y, m in months:
        paths = _paths(y, m)
        if limit is not None:
            (out_dir / ("warc.paths-%04d-%02d.txt" % (y, m))).write_text("\n".join(paths[:50]) + "\n")
            paths = paths[len(paths) // 2 : len(paths) // 2 + max(1, min(limit, 3))]
        for p in paths:
            dest = out_dir / Path(p).name
            if dest.exists():
                continue
            http.download(BASE + p, dest, max_bytes=12_000_000 if limit is not None else None, timeout=600)
            files.append(str(dest))
            n += 1
    return {
        "files": files[:20],
        "records": n,
        "notes": "%d WARC files (sample = first 12 MB of each); each full file holds ~600 news pages" % n,
    }
