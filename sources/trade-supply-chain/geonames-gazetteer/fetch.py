"""Fetch geonames-gazetteer: GeoNames geographical database dump (about 13 million named places).

Files from https://download.geonames.org/export/dump/ :
  allCountries.zip     all places (tab separated, 19 columns: geonameid, name, asciiname, alternatenames,
                       lat, lon, feature class/code, country, admin1-4, population, elevation, timezone, modified)
  countryInfo.txt, admin1CodesASCII.txt, admin2Codes.txt, featureCodes_en.txt, timeZones.txt  lookups
  alternateNamesV2.zip not fetched (multi-GB name variants; add to EXTRA if needed)

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N rows of allCountries.txt read through HTTP Range from the remote zip, plus the lookups
  limit=None -> allCountries.zip (423 MB) and the lookups, resumable
"""

from pathlib import Path

from ofd import http

BASE = "https://download.geonames.org/export/dump/"
LOOKUPS = ["countryInfo.txt", "admin1CodesASCII.txt", "admin2Codes.txt", "featureCodes_en.txt", "timeZones.txt"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for n in LOOKUPS:
        dest = out_dir / n
        if not dest.exists():
            http.download(BASE + n, dest, resume=False)
        files.append(str(dest))
    rows = 0
    if limit:
        z = http.open_remote_zip(BASE + "allCountries.zip")
        buf = []
        with z.open("allCountries.txt") as fh:
            for line in fh:
                buf.append(line)
                if len(buf) >= limit:
                    break
        dest = out_dir / "allCountries_head.txt"
        dest.write_bytes(b"".join(buf))
        rows = len(buf)
        files.append(str(dest))
    else:
        dest = out_dir / "allCountries.zip"
        if not dest.exists():
            http.download(BASE + "allCountries.zip", dest, timeout=900)
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "allCountries (head rows in sample mode) plus lookup tables"}
