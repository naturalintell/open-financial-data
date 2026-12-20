"""Fetch inside-airbnb: Inside Airbnb scraped Airbnb listings and guest reviews for about 120 cities worldwide.

https://insideairbnb.com/get-the-data/ links, for each city and snapshot date, data/listings.csv.gz (host, property type, price,
neighbourhood, review scores, licence, availability), data/reviews.csv.gz (every public review with date and comment text) and
data/calendar.csv.gz (daily availability and price, not fetched here: large, numeric and repetitive).
The fetcher scrapes the page, keeps the newest snapshot per city and downloads listings and reviews.
  limit=N    -> sample mode: the first N cities; the first ~1.5 MB of each gzip is inflated to text (cut at a line end)
  limit=None -> listings.csv.gz and reviews.csv.gz of every city, resumable (existing files skipped)
"""

import re
import zlib
from pathlib import Path
from urllib.parse import quote

from ofd import http

PAGE = "https://insideairbnb.com/get-the-data/"
PREFIX = "https://data.insideairbnb.com/"


def snapshots():
    html = http.get_text(PAGE, timeout=120)
    found = re.findall(r'https://data\.insideairbnb\.com/([^"\s]+?)/(\d{4}-\d{2}-\d{2})/data/listings\.csv\.gz', html)
    latest = {}
    for city, date in found:
        if city not in latest or date > latest[city]:
            latest[city] = date
    if not latest:
        raise http.FetchError("no listings links found on %s" % PAGE, None, PAGE)
    return sorted(latest.items())


def url(city, date, name):
    return PREFIX + quote("%s/%s/data/%s.csv.gz" % (city, date, name), safe="/")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    snaps = snapshots()
    if limit is not None:
        snaps = snaps[:limit]
    files, records = [], 0
    for city, date in snaps:
        slug = city.replace("/", "__")
        for name in ("listings", "reviews"):
            u = url(city, date, name)
            if limit is None:
                dest = out_dir / ("%s__%s__%s.csv.gz" % (slug, date, name))
                if not dest.exists():
                    http.download(u, dest, timeout=600, retries=4)
            else:
                raw = http.get(u, max_bytes=1_500_000, timeout=120).content
                text = zlib.decompressobj(31).decompress(raw)
                text = text[: text.rfind(b"\n") + 1]
                dest = out_dir / ("%s__%s__%s.sample.csv" % (slug, date, name))
                dest.write_bytes(text)
                records += text.count(b"\n") - 1
            files.append(str(dest))
    return {"files": files, "records": records, "notes": "%d city snapshots (newest per city)" % len(snaps)}
