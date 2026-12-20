"""Fetch census-public-pensions-survey: Census Bureau Annual Survey of Public Pensions (ASPP), 1993-present.

Files live in open Apache directory listings under https://www2.census.gov/programs-surveys/aspp/:
  datasets/{year}/aspp-historical-datasets/   unit-level files (one row per pension system and item code)
  tables/{year}/                              published summary tables (xls/xlsx)
  technical-documentation/                    file layouts, code lists
The fetcher walks those listings recursively and saves every data file (txt, csv, dsv, xls, xlsx, zip).
The keyed API dataset (https://api.census.gov/data/timeseries/govspension, 2012+) is a lead.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest unit-level dataset files (datasets/ tree, newest year first)
  limit=None -> every file under datasets/, tables/ and technical-documentation/ (resumable)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

ROOT = "https://www2.census.gov/programs-surveys/aspp/"
KEEP = (".txt", ".csv", ".dsv", ".xls", ".xlsx", ".zip", ".pdf", ".json")
HREF = re.compile(r'<a href="([^"?#]+)"')


def _list(url):
    html = http.get_text(url)
    names = []
    for h in HREF.findall(html):
        if h.startswith(("/", "http", "?")) or h.startswith(".."):
            continue
        names.append(h)
    return names


def _walk(url, rel=""):
    """Yield (file_url, relative_path) under a directory listing, subdirectories in reverse order (newest year first)."""
    entries = _list(url)
    dirs = sorted([n for n in entries if n.endswith("/")], reverse=True)
    files = [n for n in entries if not n.endswith("/")]
    for f in files:
        if f.lower().endswith(KEEP):
            yield url + f, rel + f
    for d in dirs:
        yield from _walk(url + d, rel + d)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    trees = ["datasets/"] if limit is not None else ["datasets/", "tables/", "technical-documentation/"]
    files, n, total = [], 0, 0
    for tree in trees:
        for url, rel in _walk(ROOT + tree, tree):
            if limit is not None and n >= limit:
                break
            dest = out_dir / urllib.parse.unquote(rel)
            if not dest.exists():
                info = http.download(url, dest)
                total += info.get("bytes", 0)
            files.append(str(dest))
            n += 1
    return {"files": files[:20], "records": n, "notes": "%d files" % n}
