"""Fetch geonames-postal-codes: GeoNames postal code database (about 120 countries, with place names, admin codes, lat/lng).

https://download.geonames.org/export/zip/  allCountries.zip (tab-delimited: country, postal code, place name,
admin1 name/code, admin2 name/code, admin3 name/code, latitude, longitude, accuracy). For CA, NL and GB the
allCountries file only has the outward part of the codes; the full codes are in CA_full.csv.zip, NL_full.csv.zip and
GB_full.csv.zip. CC BY 4.0 (the GB file carries Royal Mail copyright).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of allCountries.txt and GB_full.txt, read through HTTP Range requests
  limit=None -> allCountries.zip, CA_full, NL_full, GB_full zips downloaded and unzipped to .txt, resumable
"""

import zipfile
from pathlib import Path

from ofd import http

BASE = "https://download.geonames.org/export/zip/"
FILES = [
    ("allCountries.zip", "allCountries.txt"),
    ("GB_full.csv.zip", "GB_full.txt"),
    ("CA_full.csv.zip", "CA_full.txt"),
    ("NL_full.csv.zip", "NL_full.txt"),
]
SAMPLE_FILES = FILES[:2]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for zname, member in SAMPLE_FILES if limit is not None else FILES:
        dest = out_dir / member
        if limit is None:
            if dest.exists():
                files.append(str(dest))
                continue
            zpath = out_dir / zname
            http.download(BASE + zname, zpath)
            with zipfile.ZipFile(zpath) as zf:
                name = [n for n in zf.namelist() if n.lower().endswith(".txt") and n.lower() != "readme.txt"][0]
                with zf.open(name) as src, open(dest, "wb") as out:
                    while True:
                        buf = src.read(1 << 20)
                        if not buf:
                            break
                        out.write(buf)
            zpath.unlink()
            files.append(str(dest))
            continue
        z = http.open_remote_zip(BASE + zname)
        name = [n for n in z.namelist() if n.lower().endswith((".txt", ".csv")) and "readme" not in n.lower()][0]
        lines = []
        with z.open(name) as fh:
            for _ in range(limit):
                ln = fh.readline()
                if not ln:
                    break
                lines.append(ln.decode("utf-8", errors="replace").rstrip("\n"))
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        files.append(str(dest))
        rows += len(lines)
    return {"files": files, "records": rows, "notes": "GeoNames postal code dumps"}
