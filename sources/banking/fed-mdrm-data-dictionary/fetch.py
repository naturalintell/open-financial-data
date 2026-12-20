"""Fetch fed-mdrm-data-dictionary: the Federal Reserve MDRM (Micro Data Reference Manual) item dictionary.

One zip (about 8 MB) holds MDRM_CSV.csv (91 MB, ~1.3M physical lines): every reporting-series mnemonic + item
code (the 8-character MDRM identifiers such as RCON2170 or BHCK2170) with item name, reporting form, start/end
dates, confidentiality and the long item description / glossary text. These identifiers are the column names
of Call Reports (FFIEC 031/041/051), FR Y-9C, FR Y-14, FR 2900 etc.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N * 1500 bytes of MDRM_CSV.csv, read through HTTP Range requests
                (the zip is not downloaded), cut at a line boundary
  limit=None -> the whole zip saved as-is, plus MDRM_CSV.csv and the README extracted (skips existing files)
"""

import zipfile
from pathlib import Path

from ofd import http

URL = "https://www.federalreserve.gov/apps/mdrm/pdf/MDRM.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "MDRM.zip"
        if not dest.exists():
            http.download(URL, dest)
        with zipfile.ZipFile(dest) as z:
            z.extractall(out_dir)
        files = [str(p) for p in sorted(out_dir.iterdir())]
        n = sum(1 for _ in open(out_dir / "MDRM_CSV.csv", "rb"))
        return {"files": files, "records": n, "notes": "full zip + extracted csv, %d physical lines" % n}
    z = http.open_remote_zip(URL)
    name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
    with z.open(name) as fh:
        raw = fh.read(int(limit) * 1500)
    raw = raw[: raw.rfind(b"\n") + 1]
    dest = out_dir / name
    dest.write_bytes(raw)
    readme = next((n for n in z.namelist() if n.lower().endswith(".txt")), None)
    files = [str(dest)]
    if readme:
        (out_dir / Path(readme).name).write_bytes(z.read(readme))
        files.append(str(out_dir / Path(readme).name))
    return {"files": files, "records": raw.count(b'\n"'), "notes": "sample: first %d bytes of %s" % (len(raw), name)}
