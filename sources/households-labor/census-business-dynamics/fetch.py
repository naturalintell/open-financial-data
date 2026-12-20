"""Fetch census-business-dynamics: Census Bureau business statistics on firms and establishments.

Three keyless bulk families:
  BDS  Business Dynamics Statistics, latest vintage: www2.census.gov/programs-surveys/bds/tables/time-series/{vintage}/bds{vintage}*.csv
       (establishment/firm entry, exit, job creation and destruction by year x age x size x sector x state/metro)
  CBP  County Business Patterns, every year 1986-latest: .../cbp/datasets/{year}/cbp{yy}{co,st,us,msa,...}.zip and zbp{yy}detail.zip
       (establishments, employment, payroll, size classes by NAICS x county / state / ZIP)
  BFS  Business Formation Statistics monthly: https://www.census.gov/econ/bfs/csv/bfs_monthly.csv (new business applications)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of bds{latest}.csv, of the newest county CBP zip (read through Range) and of bfs_monthly.csv
  limit=None -> all BDS csvs of the latest vintage, all CBP zips/txt of every year, the BFS csv (resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

B = "https://www2.census.gov/programs-surveys/"
BFS = "https://www.census.gov/econ/bfs/csv/bfs_monthly.csv"
CBP_RE = re.compile(r"^(cbp|zbp)\d\d.*\.(zip|txt)$")


def _names(url):
    return re.findall(r'<a href="([^"?/][^"]*)"', http.get_text(url))


def _years(url):
    return sorted(re.findall(r'<a href="(\d{4})/"', http.get_text(url)))


def _head_csv(url, dest, limit):
    raw = http.get(url, max_bytes=max(100_000, limit * 600)).content
    lines = raw.decode("utf-8", errors="replace").split("\n")[: limit + 1]
    Path(dest).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines) - 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    vintage = _years(B + "bds/tables/time-series/")[-1]
    bds_url = "%sbds/tables/time-series/%s/" % (B, vintage)
    cbp_years = _years(B + "cbp/datasets/")
    if limit is not None:
        d = out_dir / ("bds%s.csv" % vintage)
        rows += _head_csv(bds_url + "bds%s.csv" % vintage, d, limit)
        files.append(str(d))
        y = cbp_years[-1]
        name = "cbp%s%s.zip" % (y[2:], "co")
        z = http.open_remote_zip("%scbp/datasets/%s/%s" % (B, y, name))
        member = z.namelist()[0]
        d = out_dir / member
        with z.open(member) as src, open(d, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1
        files.append(str(d))
        d = out_dir / "bfs_monthly.csv"
        rows += _head_csv(BFS, d, limit)
        files.append(str(d))
        return {"files": files, "records": rows, "notes": "BDS vintage %s, CBP %s, BFS monthly" % (vintage, y)}
    n = 0
    for name in _names(bds_url):
        if name.endswith(".csv"):
            dest = out_dir / "bds" / vintage / name
            if not dest.exists():
                http.download(bds_url + name, dest)
            files.append(str(dest))
            n += 1
    for y in cbp_years:
        for name in _names("%scbp/datasets/%s/" % (B, y)):
            if CBP_RE.match(name):
                dest = out_dir / "cbp" / y / name
                if not dest.exists():
                    http.download("%scbp/datasets/%s/%s" % (B, y, name), dest)
                files.append(str(dest))
                n += 1
    dest = out_dir / "bfs" / "bfs_monthly.csv"
    http.download(BFS, dest, resume=False)  # small and revised every month: always refresh
    files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d files" % (n + 1)}
