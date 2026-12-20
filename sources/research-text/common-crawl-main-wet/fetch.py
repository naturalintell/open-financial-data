"""Fetch common-crawl-main-wet: plain-text extracts (WET files) of the Common Crawl main web crawls, 2008 to present.

Layout (official, keyless, https://data.commoncrawl.org, also s3://commoncrawl):
  https://index.commoncrawl.org/collinfo.json                       list of crawls (CC-MAIN-YYYY-WW)
  crawl-data/<crawl>/wet.paths.gz                                   ~90,000 WET files per crawl, ~100-150 MB gz each
  crawl-data/<crawl>/segments/<seg>/wet/CC-MAIN-...-wet-<n>.warc.wet.gz
Each WET file is a WARC of conversion records: WARC-Target-URI plus the page's extracted plain text.
There is NO finance filter upstream. Cut it downstream by (a) domain list taken from common-crawl-finance-domain-index,
(b) URL patterns (/investor, /ir/, /markets/, /finance/) or (c) a keyword classifier, as measured in source.json.

fetch(out_dir, limit=None)
  limit=N    -> the first 12 MB of N WET files (default 1) of the newest complete crawl; gzip members are
                independent so a truncated file is valid up to the cut.
  limit=None -> every WET file of every crawl in CRAWLS (default: newest 4 crawls), resumable. Choose the crawls and
                a domain filter in the collection run; the full archive is hundreds of TB.
Be polite: few parallel connections; 503 SlowDown means back off.
"""

import gzip
import re
from pathlib import Path

from ofd import http

BASE = "https://data.commoncrawl.org/"


def _crawls():
    """Crawl ids, newest first. The index server is shared and sometimes refuses connections; the static
    listing on data.commoncrawl.org carries the same ids, so fall back to it."""
    try:
        info = http.get_json("https://index.commoncrawl.org/collinfo.json", timeout=60, retries=1)
        return [c["id"] for c in info]
    except http.FetchError:
        page = http.get_text(BASE + "crawl-data/index.html", timeout=120)
        return sorted(set(re.findall(r"CC-MAIN-20\d\d-\d\d", page)), reverse=True)


def _wet_paths(crawl):
    try:
        raw = http.get(BASE + "crawl-data/%s/wet.paths.gz" % crawl, retries=6).content
    except http.FetchError as e:
        if e.status in (403, 404):
            return []
        raise
    return gzip.decompress(raw).decode().split()


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    crawls = _crawls()
    files, n = [], 0
    if limit is not None:
        for crawl in crawls[:6]:
            paths = _wet_paths(crawl)
            if paths:
                break
        k = max(1, min(limit, 3))
        for p in paths[len(paths) // 2 : len(paths) // 2 + k]:
            dest = out_dir / Path(p).name
            http.download(BASE + p, dest, max_bytes=12_000_000, timeout=300)
            files.append(str(dest))
            n += 1
        return {"files": files, "records": n, "notes": "crawl %s: %d WET files of %d (first 12 MB each)" % (crawl, n, len(paths))}
    for crawl in crawls[:4]:
        for p in _wet_paths(crawl):
            dest = out_dir / crawl / Path(p).name
            if dest.exists():
                continue
            http.download(BASE + p, dest, timeout=900)
            n += 1
            if len(files) < 30:
                files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d WET files" % n}
