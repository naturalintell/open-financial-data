"""Fetch census-sipp: Survey of Income and Program Participation (SIPP) public-use files, annual panel-year CSV zips.

https://www2.census.gov/programs-surveys/sipp/data/datasets/{year}/pu{year}_csv.zip : one pipe-delimited person-month file (pu{year}.csv, about 3.4 GB)
with income by source, assets and liabilities, programme participation, employment, health insurance, debt. Replicate-weight zips (rw*) are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N lines of the newest pu{year}.csv read from the remote zip by Range requests
  limit=None -> every pu{year}_csv.zip that exists (2018 onward) plus schema json, resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/sipp/data/datasets/"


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
    return sorted(n.rstrip("/") for n, d in _list(BASE) if d and re.fullmatch(r"20\d\d/", n) and int(n[:4]) >= 2018)


def _pu(year):
    try:
        return [n for n, d in _list("%s%s/" % (BASE, year)) if re.fullmatch(r"pu\d{4}(_csv\.zip|_schema\.json)", n)]
    except http.FetchError:
        return []


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        for year in reversed(_years()):
            names = [n for n in _pu(year) if n.endswith("_csv.zip")]
            if names:
                break
        url = "%s%s/%s" % (BASE, year, names[0])
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        with z.open(member) as fh:
            lines = [fh.readline() for _ in range(limit + 1)]
        dest = out_dir / (member.rsplit(".", 1)[0] + "_head.psv")
        dest.write_bytes(b"".join(lines))
        files.append(str(dest))
        size = z.getinfo(member).file_size
        return {"files": files, "records": len(lines) - 1, "notes": "%s: %s is %d bytes uncompressed" % (url, member, size)}
    for year in _years():
        for name in _pu(year):
            dest = out_dir / year / name
            if not dest.exists():
                http.download("%s%s/%s" % (BASE, year, name), dest)
            files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files; unzip pu{year}.csv, pipe-delimited" % len(files)}
