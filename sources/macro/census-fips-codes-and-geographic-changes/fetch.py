"""Fetch census-fips-codes-and-geographic-changes: Census FIPS/GEOID code lists and boundary-change notes.

Reference tables on https://www2.census.gov/geo/docs/reference/:
  codes2020/national_*.txt   2020 codes: state, county, county subdivision, place, place-by-county, school district,
                             AIANNH, 116th/117th CD, state legislative upper/lower, voting district
  codes/                     2013 codes (national_county.txt, COUSUB, PLACE, SD, VTD, AIA lists), for older joins
  bndrychange/national_gcn_*.txt   Geographic Change Notes: every boundary/name/code change 1970-present, by year
  county_adjacency/          county adjacency lists 2010 and 2023-2026
  ct_change/                 Connecticut counties to planning-region crosswalk
  cenpop2020/                population-weighted centers: state and national county file

fetch(out_dir, limit=None)
  limit=N    -> sample mode: each file cut to its first N rows via a Range request
  limit=None -> every file above, resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/geo/docs/reference/"
# (directory, regex the file name must match)
SETS = [
    ("codes2020/", r"national_.*\.txt"),
    ("codes/", r"(national_county|AIAlist|COUSUBlist|PLACElist|SDlist|VTDlist)\.txt"),
    ("bndrychange/", r"national_gcn_.*\.txt"),
    ("county_adjacency/", r"county_adjacency\d+\.txt"),
    ("ct_change/", r".*\.txt"),
    ("cenpop2020/", r"CenPop2020_.*\.txt"),
    ("cenpop2020/county/", r"CenPop2020_Mean_CO\.txt"),
]


def jobs():
    out = []
    for d, pat in SETS:
        html = http.get_text(BASE + d)
        names = sorted(set(re.findall(r'href="([^"?/][^"]*)"', html)))
        for n in names:
            if re.fullmatch(pat, n):
                out.append((d, n))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    todo = jobs()
    for d, name in todo:
        dest = out_dir / (d.strip("/").replace("/", "_") + "__" + name)
        url = BASE + d + name
        if limit is None:
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        raw = http.get(url, max_bytes=max(2000, limit * 250)).content
        lines = raw.decode("utf-8-sig", errors="replace").split("\n")[: limit + 1]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += len(lines) - 1
    return {"files": files, "records": rows, "notes": "%d reference files" % len(todo)}
