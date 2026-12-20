"""Fetch czech-obchodni-rejstrik-open-data: Czech commercial register (Obchodni rejstrik) open data.

dataor.justice.cz publishes CKAN datasets named {legal-form}-{full|actual}-{court}-{year}, each with
gzip CSV and XML files. Rows are one entity (ico, name, udaje = all register entries with validity
dates: name, seat, legal form, statutory body, shareholders, share capital, scope of business,
liquidation and insolvency entries, deposited-document references).
  full   = complete history of each entity as of the year file
  actual = only currently valid entries
The year files are cumulative snapshots, so the latest year is the one that matters; older years are
optional (set YEARS below) and hold mostly the same entities.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N datasets of the latest year (full), truncated to 400 KB each
  limit=None -> every {full} dataset of the latest year, whole files (about 0.7 GB gzip), resumable
"""

import re
import zlib
from pathlib import Path

from ofd import http

CKAN = "https://dataor.justice.cz/api/3/action/package_list"
FILE = "https://dataor.justice.cz/api/file/%s.csv.gz"
KIND = "full"  # "full" (complete history) or "actual" (currently valid entries)
YEARS = 1  # how many most recent years to fetch in full mode
SAMPLE_BYTES = 400 << 10
PREFERRED = ["sro", "as", "sp", "ks", "vos", "sf", "dr", "ops", "np", "ustav"]


def _datasets():
    names = http.get_json(CKAN)["result"]
    pat = re.compile(r"^(?P<form>.+?)-(?P<kind>full|actual)-(?P<court>.+)-(?P<year>\d{4})$")
    rows = []
    for n in names:
        m = pat.match(n)
        if m and m["kind"] == KIND:
            rows.append((int(m["year"]), m["form"], m["court"], n))
    years = sorted({r[0] for r in rows}, reverse=True)[:YEARS]
    rows = [r for r in rows if r[0] in years]
    rank = {f: i for i, f in enumerate(PREFERRED)}
    rows.sort(key=lambda r: (-r[0], rank.get(r[1], 99), r[1], r[2]))
    return [r[3] for r in rows]


def _partial_gunzip(src, dest):
    """Decompress as much of a (possibly truncated) gzip file as is present."""
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    n = 0
    with open(src, "rb") as fi, open(dest, "wb") as fo:
        while True:
            buf = fi.read(1 << 16)
            if not buf:
                break
            try:
                out = d.decompress(buf)
            except zlib.error:
                break
            fo.write(out)
            n += len(out)
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = _datasets()
    if limit is not None:
        names = names[:limit]
    files, rows = [], 0
    for name in names:
        gz = out_dir / (name + ".csv.gz")
        if limit is not None:
            http.download(FILE % name, gz, max_bytes=SAMPLE_BYTES, resume=False)
            csv = out_dir / (name + ".sample.csv")
            _partial_gunzip(gz, csv)
            rows += max(0, csv.read_text(encoding="utf-8", errors="replace").count('\n"'))
            files += [str(gz), str(csv)]
        else:
            if not gz.exists():
                http.download(FILE % name, gz)
            files.append(str(gz))
    return {"files": files[:20], "records": rows, "notes": "%d datasets (%s, newest year)" % (len(names), KIND)}
