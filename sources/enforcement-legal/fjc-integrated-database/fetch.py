"""Fetch fjc-integrated-database: Federal Judicial Center Integrated Database (civil case table) via the Free Law Project bulk mirror.

fjc.gov itself disallows /research/idb/ in robots.txt and hides the files behind a JavaScript antibot form, so this
fetcher does not touch fjc.gov. CourtListener's public S3 bucket publishes a dated bz2 CSV copy of the IDB case table
(bulk-data/fjc-integrated-database-YYYY-MM-DD.csv.bz2, ~280 MB), loaded from the FJC files.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows, decoded from the first few MB of the newest bz2 by a Range request
  limit=None -> download the newest snapshot whole (resumable .part handling is done by http.download)
"""

import bz2
import re
from pathlib import Path

from ofd import http

BUCKET = "https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/"
PREFIX = "bulk-data/fjc-integrated-database-"


def latest_key():
    """Newest dated, non-empty key under the prefix (the bucket also holds empty placeholder keys)."""
    best = None
    marker = ""
    while True:
        t = http.get_text(BUCKET, params={"prefix": PREFIX, "marker": marker, "max-keys": 1000})
        keys = re.findall(r"<Key>(.*?)</Key>.*?<Size>(\d+)</Size>", t)
        for key, size in keys:
            m = re.match(re.escape(PREFIX) + r"(\d{4}-\d\d-\d\d)\.csv\.bz2$", key)
            if m and int(size) > 1_000_000 and (best is None or m.group(1) > best[0]):
                best = (m.group(1), key, int(size))
        if "<IsTruncated>true" in t and keys:
            marker = keys[-1][0]
        else:
            return best


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    date, key, size = latest_key()
    if limit is not None:
        raw = http.get(BUCKET + key, max_bytes=1_000_000 + limit * 300).content
        text = bz2.BZ2Decompressor().decompress(raw).decode("utf-8", "replace")
        lines = text.split("\n")[: limit + 1]  # header + rows
        out = out_dir / "fjc_idb_sample.csv"
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {
            "files": [str(out)],
            "records": max(len(lines) - 1, 0),
            "notes": "snapshot %s is %.0f MB compressed; sample = first rows of the bz2" % (date, size / 1e6),
        }
    dest = out_dir / Path(key).name
    if not dest.exists():
        http.download(BUCKET + key, dest, timeout=600)
    return {"files": [str(dest)], "records": 1, "notes": "snapshot %s, %.0f MB compressed" % (date, size / 1e6)}
