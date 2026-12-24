"""Fetch census-cps-basic-monthly: Current Population Survey basic monthly public-use microdata (BLS/Census).

Per year the Census file server has {yyyy}/basic/ with, for each month, one of
  {mon}{yy}pub.csv        (2020 onwards; ~110-125 MB, comma separated with header)
  {mon}{yy}pub.dat.gz     (1994 onwards; fixed width, needs the year's Record_Layout txt)
plus the year's record layout / code list text file.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the newest monthly CSV (Range read, partial last line dropped) and
                the year's record layout file
  limit=None -> every month 1994..latest (CSV where offered, else dat.gz) plus layouts, resumable
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/cps/datasets/"
FIRST_YEAR = 1994
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _years_newest_first():
    ys = sorted((int(y) for y in re.findall(r'<a href="(\d{4})/"', http.get_text(BASE)) if int(y) >= FIRST_YEAR), reverse=True)
    return ys


def _month_files(year):
    """[(month_index, filename)] for one year, preferring csv over dat.gz; plus layout/doc txt names."""
    names = re.findall(r'<a href="([^"?/][^"]*)"', http.get_text("%s%d/basic/" % (BASE, year)))
    by_month, zips = {}, {}
    for n in names:
        m = re.match(r"([a-z]{3})\d\dpub\.(csv|dat\.gz|zip)$", n)
        if m and m.group(1) in MONTHS:
            i = MONTHS.index(m.group(1))
            if n.endswith(".zip"):
                zips[i] = n
            elif i not in by_month or n.endswith(".csv"):
                by_month[i] = n
    for i, n in zips.items():
        by_month.setdefault(i, n)
    _month_files.zips = getattr(_month_files, "zips", {})
    _month_files.zips[year] = zips
    docs = [n for n in names if n.lower().endswith(".txt") and "layout" in n.lower()]
    return sorted(by_month.items(), reverse=True), docs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, n = [], 0, 0
    for year in _years_newest_first():
        months, docs = _month_files(year)
        if not months:
            continue
        if limit is not None:
            name = [f for _, f in months if f.endswith(".csv")][0]
            raw = http.get("%s%d/basic/%s" % (BASE, year, name), max_bytes=max(200_000, limit * 1200)).content
            lines = raw.decode("utf-8", errors="replace").split("\n")[: limit + 1]
            dest = out_dir / name
            dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
            rows += len(lines) - 1
            files.append(str(dest))
            if docs:
                d = out_dir / docs[0]
                http.download("%s%d/basic/%s" % (BASE, year, docs[0]), d)
                files.append(str(d))
            return {"files": files, "records": rows, "notes": "newest year %d, file %s" % (year, name)}
        for i, name in months:
            dest = out_dir / str(year) / name
            if not dest.exists():
                http.download("%s%d/basic/%s" % (BASE, year, name), dest)
            if name.endswith(".gz") and dest.read_bytes()[:2] != b"\x1f\x8b":
                # at least one published .dat.gz (September 2018) is an error page; the month's .zip holds the data
                alt = _month_files.zips.get(year, {}).get(i)
                if alt:
                    dest.unlink()
                    dest = out_dir / str(year) / alt
                    if not dest.exists():
                        http.download("%s%d/basic/%s" % (BASE, year, alt), dest)
            files.append(str(dest))
            n += 1
        for d in docs:
            dest = out_dir / str(year) / d
            if not dest.exists():
                http.download("%s%d/basic/%s" % (BASE, year, d), dest)
    return {"files": files[:20], "records": 0, "notes": "%d monthly files" % n}
