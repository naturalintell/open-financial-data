"""Fetch statmt-news-crawl: WMT News Crawl, monolingual news text by language and year (CC0 packaging).

https://data.statmt.org/news-crawl/<lang>/news.<YYYY>.<lang>.shuffled.deduped.gz : one sentence per line, shuffled and
de-duplicated, 2007 to 2025, 60 languages. English is the default here (about 26 GB compressed); set NEWSCRAWL_LANGS
to a comma list (for example "en,de,fr,es") to fetch other languages in the full run.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N sentences from the start of the newest English year, read via a byte-limited
                ranged download and decompressed with zlib (the lines are shuffled, so it is a random sample)
  limit=None -> every year file for the languages, resumable (existing files are skipped)
"""

import os
import re
import zlib
from pathlib import Path

from ofd import http

BASE = "https://data.statmt.org/news-crawl/%s/"


def year_files(lang):
    html = http.get_text(BASE % lang)
    names = sorted(set(re.findall(r'href="(news\.\d{4}\.%s\.shuffled\.deduped\.gz)"' % re.escape(lang), html)), reverse=True)
    return names


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    langs = [x.strip() for x in os.environ.get("NEWSCRAWL_LANGS", "en").split(",") if x.strip()]
    files, total = [], 0
    if limit is not None:
        name = year_files("en")[0]
        raw = http.get(BASE % "en" + name, max_bytes=max(200_000, limit * 45)).content
        text = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw).decode("utf-8", errors="replace")
        rows = text.split("\n")[:-1][:limit]  # drop the possibly truncated last line
        dest = out_dir / ("sample." + name.replace(".gz", ".txt"))
        dest.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return {"files": [str(dest)], "records": len(rows), "notes": "first %d sentences of %s (shuffled)" % (len(rows), name)}
    for lang in langs:
        for name in year_files(lang):
            dest = out_dir / lang / name
            if not dest.exists():
                http.download(BASE % lang + name, dest)
            files.append(str(dest))
            total += dest.stat().st_size
    return {"files": files[:60], "records": len(files), "notes": "%d files, %.1f GB compressed" % (len(files), total / 1e9)}
