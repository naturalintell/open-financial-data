"""Fetch eu-ets-eutl: EU Emissions Trading System, Union Registry public extracts (EUTL).

The Union Registry website loads its download page from a JSON list (undocumented but stable for years):
https://union-registry-data.ec.europa.eu/api/data-download . Each entry is a file: daily CSV extracts of
accounts / operators (installations, aircraft operators, shipping) / yearly activity (verified emissions,
free allocation, surrendered units, 2005-2030 grid), registry holdings, the transactions zip, and yearly
compliance and verified-emissions workbooks. Fetched exactly as published (csv.gz, zip, xlsx).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the same list, but files larger than 8 MB are cut after 3 MB
  limit=None -> every file complete (resumable)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

LISTING = "https://union-registry-data.ec.europa.eu/api/data-download"


def _filename(item):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(item["url"]).query)
    name = q.get("filename", [Path(urllib.parse.urlparse(item["url"]).path).name])[0]
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = http.get_json(LISTING)
    files, truncated = [], 0
    for item in items:
        dest = out_dir / _filename(item)
        if not dest.exists():
            cap = None
            if limit is not None:
                size = http.content_length(item["url"])
                if size and size > 8 * 1024 * 1024:
                    cap = 3 * 1024 * 1024
                    truncated += 1
            http.download(item["url"], dest, max_bytes=cap, timeout=300)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "%d files from the registry listing%s" % (len(files), "; %d cut at 3 MB" % truncated if truncated else ""),
    }
