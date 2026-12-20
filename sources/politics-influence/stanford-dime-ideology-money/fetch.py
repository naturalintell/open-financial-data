"""Fetch stanford-dime-ideology-money: DIME v4.0 (Bonica, Stanford Libraries), 1979-2024.

Files are public Dropbox "dl=1" links listed on https://data.stanford.edu/dime . The fetcher reads that page to get the current
links (they carry rlkey tokens that change between releases), then downloads:
  dime_recipients_1979_2024.csv.gz        candidates / committees with CFscores (30 MB)
  dime_contributors_1979_2024.csv.gz      individual donors and PACs with CFscores (3 GB)
  contribDB_<even year>.csv.gz            itemized contributions per two-year cycle, federal and state, 1980-2024 (about 80 GB gz)
The office-grouped files (president, governor, judicial), the sparse matrix and the 130 GB SQLite are regroupings of the same
rows and are NOT fetched.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N MiB (compressed) of the recipients file and of contribDB_1980, gunzipped and cut at a row boundary
  limit=None -> all files above, resumable (.part files via http.download)
"""

import re
import zlib
from pathlib import Path

from ofd import http

PAGE = "https://data.stanford.edu/dime"


def _links():
    t = http.get_text(PAGE)
    out = {}
    for m in re.finditer(r'href="(https://www\.dropbox\.com/scl/fi/[^"]+/([^/?"]+\.csv\.gz)\?[^"]+)"', t):
        out[m.group(2)] = m.group(1).replace("&amp;", "&")
    return out


def _want(name):
    return name.startswith("dime_recipients_1979") or name.startswith("dime_contributors_") or re.match(r"contribDB_\d{4}\.csv\.gz$", name)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    links = {k: v for k, v in _links().items() if _want(k)}
    if not links:
        raise RuntimeError("no DIME download links found on %s" % PAGE)
    files, rows = [], 0
    if limit is not None:
        for name in ("dime_recipients_1979_2024.csv.gz", "contribDB_1980.csv.gz"):
            raw = http.get(links[name], max_bytes=limit * 1024 * 1024).content
            text = zlib.decompressobj(31).decompress(raw)  # gzip stream, prefix only
            if b"\n" in text:
                text = text[: text.rindex(b"\n") + 1]
            dest = out_dir / name[:-3]
            dest.write_bytes(text)
            files.append(str(dest))
            rows += text.count(b"\n") - 1
        return {"files": files, "records": rows, "notes": "first %d MiB (compressed) of two files, decompressed" % limit}
    for name in sorted(links):
        dest = out_dir / name
        if not dest.exists():
            http.download(links[name], dest, timeout=600)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "full gz files downloaded"}
