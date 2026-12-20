"""Fetch census-gazetteer-files: Census Gazetteer files (internal point latitude/longitude and land/water area).

https://www2.census.gov/geo/docs/maps-data/data/gazetteer/<year>_Gazetteer/<year>_Gaz_<geography>_national.zip
Geographies include counties, county subdivisions, places, census tracts, ZCTAs, CBSAs, urban areas, congressional
districts, state legislative districts, school districts and AIANNH areas. Each zip holds one tab-delimited txt.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest year only, every national zip downloaded (all are under 3 MB), unzipped,
                each text file cut to its header plus N rows
  limit=None -> every year 2012 to newest, every national zip, unzipped to .txt, resumable (existing files skipped)
"""

import io
import re
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/"


def _years():
    html = http.get_text(BASE)
    return sorted(set(re.findall(r'href="(\d{4})_Gazetteer/"', html)), reverse=True)


def _zips(year):
    html = http.get_text("%s%s_Gazetteer/" % (BASE, year))
    return sorted(set(re.findall(r'href="([^"?/]*_national\.zip)"', html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    years = _years()
    if limit is not None:
        years = years[:1]
    files, rows = [], 0
    for y in years:
        for z in _zips(y):
            dest = out_dir / z.replace(".zip", ".txt")
            if limit is None and dest.exists():
                files.append(str(dest))
                continue
            raw = http.get("%s%s_Gazetteer/%s" % (BASE, y, z)).content
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                member = [n for n in zf.namelist() if n.lower().endswith(".txt")][0]
                text = zf.read(member).decode("utf-8-sig", errors="replace")
            lines = text.splitlines()
            if limit is not None:
                lines = lines[: limit + 1]
            dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
            files.append(str(dest))
            rows += max(0, len(lines) - 1)
    return {"files": files, "records": rows, "notes": "years: %s" % ", ".join(years)}
