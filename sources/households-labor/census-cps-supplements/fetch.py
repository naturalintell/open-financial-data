"""Fetch census-cps-supplements: CPS monthly supplements public-use microdata (Unbanked/Underbanked, Displaced Workers, Job Tenure, Computer/Internet,
Volunteering, Fertility, Food Security, Voting, ...), the *pub files.

https://www2.census.gov/programs-surveys/cps/datasets/{year}/supp/{mon}{yy}pub.zip (csv or fixed-width .dat inside). Each pub file is the full month of CPS basic respondents plus the
supplement variables. Replicate-weight files (*rep, *rep.csv) are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N lines of the newest *pub.csv, read through the remote zip by Range requests
  limit=None -> every *pub.zip for 2013 onward (108 zips, 1.46 GB compressed, about 21 GB unzipped; csv or fixed-width .dat inside depending on month), resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/cps/datasets/"
FIRST_YEAR = 2013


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


def _pub_zips(year):
    try:
        names = [n for n, d in _list("%s%d/supp/" % (BASE, year)) if not d and re.fullmatch(r"[a-z]+\d\dpub\.zip", n, re.I)]
    except http.FetchError:
        return []
    return ["%s%d/supp/%s" % (BASE, year, n) for n in sorted(names)]


def fetch(out_dir, limit=None):
    import datetime as dt

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = dt.date.today().year
    files = []
    if limit is not None:
        for year in range(this_year, FIRST_YEAR - 1, -1):
            urls = _pub_zips(year)
            if urls:
                break
        url = urls[-1]
        z = http.open_remote_zip(url)
        member = z.namelist()[0]
        with z.open(member) as fh:
            lines = [fh.readline() for _ in range(limit + 1)]
        ext = member.rsplit(".", 1)[1].lower()  # newer zips carry a fixed-width .dat, older ones a csv
        dest = out_dir / (member.rsplit(".", 1)[0] + "_head." + ext)
        dest.write_bytes(b"".join(lines))
        return {
            "files": [str(dest)],
            "records": len(lines) - 1,
            "notes": "%s (%d bytes uncompressed); %d pub zips in %d" % (url, z.getinfo(member).file_size, len(urls), year),
        }
    for year in range(FIRST_YEAR, this_year + 1):
        for url in _pub_zips(year):
            dest = out_dir / str(year) / url.rsplit("/", 1)[1]
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d pub zips; read the csv member of each" % len(files)}
