"""Fetch france-dvf: DVF géolocalisées, every French property sale (except Alsace-Moselle and Mayotte) from the DGFiP.

The data.gouv.fr dataset "Demandes de valeurs foncières géolocalisées" (id 5cc1b94a634f4165e96436c1) is listed through the
data.gouv.fr API; each resource is a gzipped CSV (one row per mutation line: date, nature, value, address, commune INSEE code,
cadastral parcel id, built surface, rooms, land surface, lat/lon). Resources: one file per year/semester plus a single
combined dvf.csv.gz (rolling 5 years). The older per-department archive (files.data.gouv.fr/geo-dvf/latest/csv) is scheduled
for deletion on 2026-11-30, so it is not used.

  limit=N    -> sample mode: first N MB of the first yearly file, gunzipped from the truncated download
  limit=None -> every yearly/semester resource as .csv.gz (skips the combined file to avoid duplication; resumable)
"""

import zlib
from pathlib import Path

from ofd import http

API = "https://www.data.gouv.fr/api/1/datasets/5cc1b94a634f4165e96436c1/"


def resources():
    d = http.get_json(API)
    out = []
    for r in d.get("resources", []):
        url = r.get("url") or ""
        name = url.rsplit("/", 1)[-1]
        if name.endswith(".csv.gz") and name.startswith("full-"):
            out.append((name, url, r.get("filesize")))
    return sorted(out, reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = resources()
    files, records = [], 0
    if limit is not None:
        name, url, _ = res[0]
        gz = out_dir / (name + ".part_sample")
        http.download(url, gz, max_bytes=max(1, limit) * 1_000_000, resume=False)
        raw = zlib.decompressobj(31).decompress(gz.read_bytes())
        raw = raw[: raw.rfind(b"\n") + 1]  # drop the cut-off last line
        dest = out_dir / name.replace(".csv.gz", ".sample.csv")
        dest.write_bytes(raw)
        gz.unlink()
        files.append(str(dest))
        records = raw.count(b"\n") - 1
    else:
        for name, url, _ in res:
            dest = out_dir / name
            if not dest.exists():
                http.download(url, dest, timeout=300, retries=5)
            files.append(str(dest))
    return {"files": files, "records": records, "notes": "%d resources listed" % len(res)}
