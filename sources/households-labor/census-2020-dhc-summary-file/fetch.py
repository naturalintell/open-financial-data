"""Fetch census-2020-dhc-summary-file: 2020 Census Demographic and Housing Characteristics (DHC) summary file, block level.

https://www2.census.gov/programs-surveys/decennial/2020/data/demographic-and-housing-characteristics-file/{State}/{xx}2020.dhc.zip
One zip per state / DC / Puerto Rico (plus a national folder) with a geographic header file ({xx}geo2020.dhc) and about 44
pipe-delimited segment files ({xx}0000N2020.dhc), keyed by LOGRECNO, holding the DHC tables (P, H, PCT, HCT: age, sex, race,
Hispanic origin, household type and size, tenure, vacancy, group quarters) down to the census block.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of Rhode Island's geo header file and its first two data segments, read from the
                state zip through HTTP Range requests
  limit=None -> every state zip linked from the folder index (resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

B = "https://www2.census.gov/programs-surveys/decennial/2020/data/demographic-and-housing-characteristics-file/"


def _names(url):
    return re.findall(r'<a href="([^"?/][^"]*/?)"', http.get_text(url))


def _state_folders():
    return [n for n in _names(B) if n.endswith("/") and not n.startswith(("http", "/", "00"))]


def _zip_for(folder):
    zips = [n for n in _names(B + folder) if n.endswith(".zip")]
    return zips[0] if zips else None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        folder = "Rhode_Island/"
        zname = _zip_for(folder)
        z = http.open_remote_zip(B + folder + zname)
        names = sorted(z.namelist())
        geo = [m for m in names if "geo" in m.lower()][0]
        segs = [m for m in names if re.search(r"0000[12]2020\.dhc$", m)]
        for member in [geo] + segs:
            dest = out_dir / Path(member).name
            with z.open(member) as src, open(dest, "w", encoding="latin-1") as fh:
                for i, line in enumerate(io.TextIOWrapper(src, encoding="latin-1", newline="")):
                    if i >= limit:
                        break
                    fh.write(line if line.endswith("\n") else line + "\n")
                    rows += 1
            files.append(str(dest))
        return {
            "files": files,
            "records": rows,
            "notes": "%s with %d members; %d state folders" % (zname, len(names), len(_state_folders())),
        }
    n = 0
    for folder in _state_folders():
        zname = _zip_for(folder)
        if not zname:
            continue
        dest = out_dir / folder.rstrip("/") / zname
        if not dest.exists():
            http.download(B + folder + zname, dest)
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": 0, "notes": "%d state zips" % n}
