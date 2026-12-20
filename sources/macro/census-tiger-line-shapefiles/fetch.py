"""Fetch census-tiger-line-shapefiles: Census TIGER/Line boundary shapefiles (latest vintage) with attribute tables as CSV.

https://www2.census.gov/geo/tiger/TIGER<year>/<LAYER>/tl_<year>_<fips|us>_<layer>.zip  (shapefile: .shp geometry, .dbf attributes,
.prj, .shx, .xml). Boundary layers handled: STATE, COUNTY, CBSA, CSA, METDIV, ZCTA520, UAC20, CD, PLACE, COUSUB, UNSD, ELSD, SCSD,
SLDL, SLDU, TRACT, BG. The geometry is binary and not LLM text, so the corpus content measured here is the .dbf attribute table
(GEOID, NAME, LSAD, MTFCC, ALAND, AWATER, INTPTLAT, INTPTLON ...), written as csv next to the raw zip; the zip keeps the polygons for mapping.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the .dbf member of the national STATE, COUNTY, CBSA, CSA and METDIV zips read through HTTP Range requests
                (the zips are not downloaded), converted to csv, cut to N rows
  limit=None -> every layer above for the newest vintage (all states for per-state layers): zip downloaded raw + attribute csv; resumable
"""

import csv
import re
import struct
import zipfile
from pathlib import Path

from ofd import http

ROOT = "https://www2.census.gov/geo/tiger/"
LAYERS = [
    "STATE",
    "COUNTY",
    "CBSA",
    "CSA",
    "METDIV",
    "ZCTA520",
    "UAC20",
    "CD",
    "PLACE",
    "COUSUB",
    "UNSD",
    "ELSD",
    "SCSD",
    "SLDL",
    "SLDU",
    "TRACT",
    "BG",
]
SAMPLE_LAYERS = ["STATE", "COUNTY", "CBSA", "CSA", "METDIV"]


def dbf_rows(raw, max_rows=None):
    """Yield (header, rows) from raw .dbf bytes (dBase III/IV, as written by the Census Bureau)."""
    nrec, hlen, rlen = struct.unpack("<IHH", raw[4:12])
    fields, pos = [], 32
    while raw[pos] != 0x0D:
        name = raw[pos : pos + 11].split(b"\0")[0].decode("ascii", "replace")
        fields.append((name, raw[pos + 16]))
        pos += 32
    rows = []
    n = nrec if max_rows is None else min(nrec, max_rows)
    for i in range(n):
        rec = raw[hlen + i * rlen : hlen + (i + 1) * rlen]
        if len(rec) < rlen:
            break
        off, vals = 1, []
        for name, ln in fields:
            vals.append(rec[off : off + ln].decode("latin-1").strip())
            off += ln
        rows.append(vals)
    return [f[0] for f in fields], rows, nrec


def _write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def _vintage():
    html = http.get_text(ROOT)
    years = sorted(set(re.findall(r'href="TIGER(\d{4})/"', html)), reverse=True)
    for y in years:
        if http.content_length("%sTIGER%s/COUNTY/tl_%s_us_county.zip" % (ROOT, y, y)):
            return y
    raise http.FetchError("no TIGER vintage with a COUNTY layer found", None, ROOT)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    year = _vintage()
    files, rows_total = [], 0
    layers = SAMPLE_LAYERS if limit is not None else LAYERS
    for layer in layers:
        base = "%sTIGER%s/%s/" % (ROOT, year, layer)
        html = http.get_text(base)
        zips = sorted(set(re.findall(r'href="(tl_[^"]+\.zip)"', html)))
        for z in zips:
            csv_path = out_dir / z.replace(".zip", ".csv")
            if limit is not None:
                zf = http.open_remote_zip(base + z)
                dbf = [n for n in zf.namelist() if n.lower().endswith(".dbf")][0]
                with zf.open(dbf) as fh:
                    raw = fh.read()
                header, rows, nrec = dbf_rows(raw, limit)
                _write_csv(csv_path, header, rows)
                files.append(str(csv_path))
                rows_total += len(rows)
                continue
            zpath = out_dir / z
            if not zpath.exists():
                http.download(base + z, zpath)
            if not csv_path.exists():
                with zipfile.ZipFile(zpath) as zf:
                    dbf = [n for n in zf.namelist() if n.lower().endswith(".dbf")][0]
                    header, rows, nrec = dbf_rows(zf.read(dbf))
                _write_csv(csv_path, header, rows)
                rows_total += len(rows)
            files += [str(zpath), str(csv_path)]
    return {"files": files, "records": rows_total, "notes": "TIGER%s, layers: %s" % (year, ", ".join(layers))}
