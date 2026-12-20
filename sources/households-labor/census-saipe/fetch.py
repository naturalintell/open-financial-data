"""Fetch census-saipe: Small Area Income and Poverty Estimates (SAIPE), state, county and school district.

https://www2.census.gov/programs-surveys/saipe/datasets/<year>/<year>-state-and-county/est<yy>-<st>.txt (older years .dat)
https://www2.census.gov/programs-surveys/saipe/datasets/<year>/<year>-school-districts/sd<yy>-<st>.txt
https://www2.census.gov/programs-surveys/saipe/datasets/time-series/model-tables/

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N state files per product (state-and-county, school-districts) of the
                newest year, so limit=3 gives 6 files
  limit=None -> every year folder plus time-series/model-tables, txt/dat/csv only (xls/pdf are duplicates),
                resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/programs-surveys/saipe/datasets/"
DATA = re.compile(r"[\w\-]+\.(txt|dat|csv)$", re.I)


def _links(url):
    html = http.get_text(url)
    return [h for h in re.findall(r'href="([^"?][^"]*)"', html) if not h.startswith(("/", "http", "#", "?"))]


def _folder_files(folder_url):
    return [n for n in _links(folder_url) if DATA.fullmatch(n)]


def _year_folders(year):
    return [(year + "/" + h, BASE + year + "/" + h) for h in _links("%s%s/" % (BASE, year)) if h.endswith("/")]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    top = _links(BASE)
    years = sorted((h.rstrip("/") for h in top if re.fullmatch(r"\d{4}/", h)), reverse=True)
    folders = []
    if limit is not None:
        for rel, url in _year_folders(years[0]):
            files = [n for n in _folder_files(url) if re.search(r"-[a-z]{2}\.(txt|dat)$", n, re.I)]
            folders.append((rel, url, files[:limit]))
    else:
        for y in years:
            for rel, url in _year_folders(y):
                folders.append((rel, url, _folder_files(url)))
        url = BASE + "time-series/model-tables/"
        folders.append(("time-series/model-tables/", url, _folder_files(url)))
    out_files, n = [], 0
    for rel, url, names in folders:
        for name in names:
            dest = out_dir / (rel.strip("/").replace("/", "__") + "__" + name)
            if not dest.exists():
                http.download(url + name, dest)
            out_files.append(str(dest))
            n += 1
    return {"files": out_files, "records": n, "notes": "%d files from %d folders" % (n, len(folders))}
