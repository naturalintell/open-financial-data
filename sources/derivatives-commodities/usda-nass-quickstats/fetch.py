"""Fetch usda-nass-quickstats: USDA NASS Quick Stats, the full agricultural statistics database.

NASS publishes the whole Quick Stats database (Census of Agriculture and every survey: crop acreage,
yield, production, prices received, livestock inventories, farm economics, labor, environmental
practices) as five gzip-compressed tab-delimited files that are re-dated on each rebuild:
  /sites/default/files/datasets/qs.{crops|animals_products|economics|demographics|environmental}_YYYYMMDD.txt.gz
The current file names are scraped from https://www.nass.usda.gov/datasets (the date changes weekly).
The keyed Quick Stats API (quickstats.nass.usda.gov/api, free key, 50,000 rows per call) is not used.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N data rows of each of the 5 files, decompressed on the fly from
                the first ~2 MB of each gzip (HTTP Range); the full files are not downloaded
  limit=None -> all 5 .txt.gz files saved as-is (about 2.7 GB, resumable by size)
"""

import re
import zlib
from pathlib import Path

from ofd import http

PAGE = "https://www.nass.usda.gov/datasets"
BASE = "https://www.nass.usda.gov"
LINK = re.compile(r'href="(/sites/default/files/datasets/(qs\.[a-z_]+)_(\d{8})\.txt\.gz)"')


def list_files():
    html = http.get_text(PAGE)
    found = {}
    for path, stem, date in LINK.findall(html):
        found[stem] = (BASE + path, date)
    return found


def _head_rows(url, n):
    """First n data rows (plus header) of a remote .txt.gz without downloading it all."""
    need = 2_000_000
    while True:
        raw = http.get(url, max_bytes=need).content
        text = zlib.decompressobj(zlib.MAX_WBITS | 16).decompress(raw).decode("utf-8", errors="replace")
        lines = text.split("\n")[:-1]  # last line may be cut mid-row
        if len(lines) > n or need > 64_000_000:
            return lines[: n + 1]
        need *= 4


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    found = list_files()
    if not found:
        raise RuntimeError("no qs.*.txt.gz links on %s (page layout changed?)" % PAGE)
    files, rows = [], 0
    for stem, (url, date) in sorted(found.items()):
        if limit is None:
            dest = out_dir / ("%s_%s.txt.gz" % (stem, date))
            size = http.content_length(url)
            if not dest.exists() or (size and dest.stat().st_size != size):
                http.download(url, dest, resume=True)
            files.append(str(dest))
            rows += 1
        else:
            lines = _head_rows(url, limit)
            dest = out_dir / ("%s_%s.head.tsv" % (stem, date))
            dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
            files.append(str(dest))
            rows += len(lines) - 1
    return {"files": files, "records": rows, "notes": "%d Quick Stats files (%s)" % (len(found), "rows sampled" if limit else "gz saved")}
