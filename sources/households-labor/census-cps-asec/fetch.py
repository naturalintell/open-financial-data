"""Fetch census-cps-asec: CPS Annual Social and Economic Supplement (March) public-use microdata, CSV zips.

https://www2.census.gov/programs-surveys/cps/datasets/{year}/march/asecpub{yy}csv.zip holds hhpub{yy}.csv (households), ffpub{yy}.csv (families)
and pppub{yy}.csv (persons: income by source, poverty, benefits, health insurance, work experience, assets income).

fetch(out_dir, limit=None)
  limit=N    -> sample: first N lines of pppub{yy}.csv from the newest year, read from the remote zip by Range requests (no full download)
  limit=None -> every asecpub{yy}csv.zip of every year that has one, plus the format text files, resumable. Replicate-weight files are skipped.
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/cps/datasets/"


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


def _csv_zip(year):
    try:
        for n, d in _list("%s%s/march/" % (BASE, year)):
            if re.fullmatch(r"asecpub\d\dcsv\.zip", n, re.I):
                return "%s%s/march/%s" % (BASE, year, n)
    except http.FetchError:
        pass
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        for year in reversed(_years()):
            url = _csv_zip(year)
            if url:
                break
        z = http.open_remote_zip(url)
        member = [n for n in z.namelist() if n.lower().startswith("pppub")][0]
        with z.open(member) as fh:
            lines = [fh.readline() for _ in range(limit + 1)]
        dest = out_dir / (member.rsplit(".", 1)[0] + "_head.csv")
        dest.write_bytes(b"".join(lines))
        files.append(str(dest))
        info = {i.filename: i.file_size for i in z.infolist()}
        return {"files": files, "records": len(lines) - 1, "notes": "%s from %s; zip members %s" % (member, url, info)}
    for year in _years():
        url = _csv_zip(year)
        if not url:
            continue
        dest = out_dir / year / url.rsplit("/", 1)[1]
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d zips of CSV (hh/ff/pp tables per year)" % len(files)}
