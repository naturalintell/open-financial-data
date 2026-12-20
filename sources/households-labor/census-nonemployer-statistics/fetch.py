"""Fetch census-nonemployer-statistics: Census Nonemployer Statistics (NES), businesses with no payroll, by county/state/metro and NAICS.

https://www2.census.gov/programs-surveys/nonemployer-statistics/datasets/{year}/[historical-datasets/]nonemp{yy}{us|st|co|msa|csa}.zip

fetch(out_dir, limit=None)
  limit=N    -> sample: newest year's state zip, unzipped, first N rows of the text file saved as csv
  limit=None -> every zip and txt file of every year (1997-latest; early years ship state/US as plain .txt), resumable
"""

import io
import re
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/nonemployer-statistics/datasets/"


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


def _zips(year):
    return list(_walk("%s%s/" % (BASE, year), 1, lambda n: n.lower().endswith((".zip", ".txt"))))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is not None:
        year = _years()[-1]
        urls = _zips(year)
        st = [u for u in urls if re.search(r"nonemp\d\dst\.zip$", u)][0]
        raw = http.get(st).content
        zf = zipfile.ZipFile(io.BytesIO(raw))
        member = zf.namelist()[0]
        with zf.open(member) as fh:
            lines = [fh.readline().decode("utf-8", errors="replace") for _ in range(limit + 1)]
        dest = out_dir / (member.rsplit(".", 1)[0] + "_head.csv")
        dest.write_text("".join(l for l in lines if l), encoding="utf-8")
        files.append(str(dest))
        return {
            "files": files,
            "records": len([l for l in lines if l]) - 1,
            "notes": "%s %s head; year %s has %d zips" % (st.rsplit("/", 1)[1], member, year, len(urls)),
        }
    for year in _years():
        for url in _zips(year):
            dest = out_dir / year / url.rsplit("/", 1)[1]
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d zip/txt files; read zips with zipfile, member is a quoted csv/txt" % len(files)}
