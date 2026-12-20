"""Fetch boe-gilt-yield-curves: Bank of England estimated yield curves (government liability, bank liability, OIS).

The page https://www.bankofengland.co.uk/statistics/yield-curves links eleven zip archives of Excel
workbooks (nominal, real and inflation-implied gilt curves, BLC curves, OIS curves; daily and month-end;
history back to 1970 for nominal month-end). The fetcher scrapes the page for the current zip links and
downloads them as published. The workbooks stay as .xlsx: converting to CSV needs an xlsx reader, which is left
to the processing stage.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N smallest zips (the current-month archive first, about 0.3 MB)
  limit=None -> all zips (about 140 MB), resumable
"""

import json
import re
from pathlib import Path

from ofd import http

PAGE = "https://www.bankofengland.co.uk/statistics/yield-curves"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    links = sorted(set(re.findall(r'href="(/-/media/boe/files/statistics/yield-curves/[^"]+\.zip)"', html)))
    if not links:
        raise http.FetchError("no zip links found on %s" % PAGE)
    urls = ["https://www.bankofengland.co.uk" + p for p in links]
    sizes = {u: http.content_length(u) or 0 for u in urls}
    (out_dir / "manifest.json").write_text(json.dumps(sizes, indent=1), encoding="utf-8")
    order = sorted(urls, key=lambda u: sizes[u])
    if limit is not None:
        order = order[:limit]
    files = [str(out_dir / "manifest.json")]
    members = 0
    for url in order:
        dest = out_dir / url.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        import zipfile

        with zipfile.ZipFile(dest) as z:
            members += len(z.namelist())
    return {"files": files, "records": members, "notes": "records = xlsx workbooks inside %d zips (of %d)" % (len(order), len(urls))}
