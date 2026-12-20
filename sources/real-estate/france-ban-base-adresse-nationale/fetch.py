"""Fetch france-ban-base-adresse-nationale: the French national address base (about 26 million geocoded addresses).

adresses-france.csv.gz (about 950 MB gzipped) holds one row per address: id, FANTOIR street code, number, street, postcode,
INSEE commune code, Lambert-93 and WGS84 coordinates, position type, certification flag and the cadastral parcel ids
(cad_parcelles) the address sits on. Those parcel ids are the join key to DVF transactions and the cadastre.
  limit=N    -> sample mode: first N rows, read from the head of the gzip with an HTTP Range request
  limit=None -> the whole gzip file, resumable
"""

import zlib
from pathlib import Path

from ofd import http

URL = "https://adresse.data.gouv.fr/data/ban/adresses/latest/csv/adresses-france.csv.gz"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "adresses-france.csv.gz"
        if not dest.exists():
            http.download(URL, dest, timeout=600, retries=5)
        return {"files": [str(dest)], "records": 0, "notes": "gzipped CSV, ~26 M rows; not counted"}
    want = max(16384, limit * 700)
    raw = http.get(URL, max_bytes=want, timeout=120).content
    text = zlib.decompressobj(31).decompress(raw)
    lines = text.split(b"\n")
    lines = lines[: limit + 1]
    dest = out_dir / "adresses-france.sample.csv"
    dest.write_bytes(b"\n".join(lines) + b"\n")
    return {"files": [str(dest)], "records": len(lines) - 1, "notes": "first rows of adresses-france.csv.gz"}
