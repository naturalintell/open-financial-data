"""Fetch boj-time-series-flat-files: Bank of Japan Time-Series Data Search flat files (prices, flow of funds, TANKAN, balance of payments, BIS-related statistics).

https://www.stat-search.boj.or.jp/info/dload_en.html lists 16 zip files of CSV flat files (English series names).
This fetcher reads the page for the zip links, downloads each (resumable) and reports the CSV row count.

fetch(out_dir, limit=None)
  limit=N    -> the N smallest-listed zips from the page (page order), N=3 gives a few MB
  limit=None -> all 16 zips (about 20 MB zipped)
"""

import re
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://www.stat-search.boj.or.jp/info/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(BASE + "dload_en.html")
    zips = list(dict.fromkeys(re.findall(r'href="([A-Za-z0-9_\-]+\.zip)"', html)))
    if limit:
        zips = zips[:limit]
    files, rows, notes = [], 0, []
    for name in zips:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest)
        files.append(str(dest))
        n = 0
        with zipfile.ZipFile(dest) as z:
            for member in z.namelist():
                if member.lower().endswith(".csv"):
                    with z.open(member) as fh:
                        n += sum(1 for _ in fh)
                    if limit:  # sample: also unpack one readable CSV
                        out = out_dir / (name[:-4] + "__" + Path(member).name)
                        out.write_bytes(z.read(member)[:2_000_000])
                        files.append(str(out))
                        break
        rows += n
        notes.append("%s=%d lines" % (name, n))
    return {"files": files, "records": rows, "notes": "; ".join(notes)}
