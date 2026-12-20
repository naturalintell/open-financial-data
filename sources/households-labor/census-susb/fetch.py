"""Fetch census-susb: Census Statistics of US Businesses (SUSB), firm and establishment counts by size and NAICS.

https://www2.census.gov/programs-surveys/susb/datasets/{year}/ holds large tab-delimited .txt files (US/state/county/MSA by NAICS, by enterprise size,
employment size and receipts size).

fetch(out_dir, limit=None)
  limit=N    -> sample: first ~N rows of one state-by-NAICS file of the newest year via Range read
  limit=None -> every .txt file of every year (about 2.5 GB), resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/susb/datasets/"


def _list(url):
    """(name, is_dir) entries of an Apache-style index page."""
    html = http.get_text(url)
    out = []
    for h in re.findall(r'<a href="([^"?/][^"]*)"', html):
        if h.startswith(("http", "/")):
            continue
        out.append((h, h.endswith("/")))
    return out


def _walk(url, depth, accept):
    for name, is_dir in _list(url):
        if is_dir:
            if depth > 0:
                yield from _walk(url + name, depth - 1, accept)
        elif accept(name):
            yield url + name


def _years():
    return sorted(n.rstrip("/") for n, d in _list(BASE) if d and re.fullmatch(r"\d{4}/", n))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        year, name = None, None
        for y in reversed(_years()):
            names = [
                n for n, d in _list("%s%s/" % (BASE, y)) if "state_6digitnaics" in n and n.endswith(".txt") and not n.startswith("OLD")
            ]
            if names:
                year, name = y, names[0]
                break
        raw = http.get("%s%s/%s" % (BASE, year, name), max_bytes=max(2000, limit * 120)).content
        text = raw.decode("utf-8", errors="replace")
        lines = text.split("\n")[: limit + 1]
        dest = out_dir / year / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"files": [str(dest)], "records": len(lines) - 1, "notes": "%s %s head" % (year, name)}
    for year in _years():
        for url in _walk("%s%s/" % (BASE, year), 0, lambda n: n.lower().endswith(".txt")):
            dest = out_dir / year / url.rsplit("/", 1)[1]
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files" % len(files)}
