"""Fetch cepii-baci: CEPII BACI reconciled bilateral trade (HS6) plus the CEPII Gravity dataset.

BACI harmonises UN Comtrade importer and exporter declarations into one bilateral flow per
exporter (i), importer (j), HS6 product (k) and year (t), with value (v, thousand USD) and quantity (q, tonnes).
CEPII publishes one zip per HS vintage; the HS92 zip covers 1995 to the latest year and is the most complete,
the other vintages (HS96, HS02, HS07, HS12, HS17, HS22) re-code the same flows.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: reads the small code tables whole and the first N data rows of the oldest and the
                newest year inside the remote HS92 zip with HTTP Range requests (the zip is never downloaded),
                plus the first N rows of the Gravity panel.
  limit=None -> downloads the HS92 BACI zip (~2.4 GB) and the Gravity csv zip (~0.2 GB), resumable.
                Set env BACI_VINTAGES=HS92,HS12,... to also fetch other HS vintages.
"""

import os
import re
from pathlib import Path

from ofd import http

PAGE = "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37"
BACI = "https://www.cepii.fr/DATA_DOWNLOAD/baci/data/BACI_%s_%s.zip"
GRAVITY_PAGE = "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=8"
GRAVITY = "https://www.cepii.fr/DATA_DOWNLOAD/gravity/data/Gravity_csv_%s.zip"
FALLBACK_BACI, FALLBACK_GRAVITY = "V202601", "V202211"


def _version(page_url, pattern, fallback):
    try:
        found = re.findall(pattern, http.get_text(page_url))
        return sorted(set(found))[-1] if found else fallback
    except http.FetchError:
        return fallback


def _head_rows(z, member, dest, n):
    rows = 0
    with z.open(member) as src, open(dest, "wb") as out:
        for line in src:
            out.write(line)
            rows += 1
            if rows > n:  # header + n rows
                break
    return rows - 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    baci_v = _version(PAGE, r"BACI_HS92_(V\d{6}[a-z]?)\.zip", FALLBACK_BACI)
    grav_v = _version(GRAVITY_PAGE, r"Gravity_csv_(V\d{6})\.zip", FALLBACK_GRAVITY)
    files, records = [], 0
    vintages = os.environ.get("BACI_VINTAGES", "HS92").split(",") if limit is None else ["HS92"]
    for hs in vintages:
        hs = hs.strip()
        url = BACI % (hs, baci_v)
        if limit is None:
            dest = out_dir / ("BACI_%s_%s.zip" % (hs, baci_v))
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        names = z.namelist()
        data = sorted(n for n in names if re.search(r"_Y\d{4}_", n))
        for name in names:
            if name in (data[0], data[-1]):
                records += _head_rows(z, name, out_dir / ("sample_" + name), limit)
                files.append(str(out_dir / ("sample_" + name)))
            elif name not in data and z.getinfo(name).file_size < 2_000_000:
                (out_dir / name).write_bytes(z.read(name))
                files.append(str(out_dir / name))
    gurl = GRAVITY % grav_v
    if limit is None:
        gdest = out_dir / ("Gravity_csv_%s.zip" % grav_v)
        if not gdest.exists():
            http.download(gurl, gdest)
        files.append(str(gdest))
    else:
        gz = http.open_remote_zip(gurl)
        panel = [n for n in gz.namelist() if n.startswith("Gravity_V")][0]
        records += _head_rows(gz, panel, out_dir / ("sample_" + panel), limit)
        files.append(str(out_dir / ("sample_" + panel)))
        cn = [n for n in gz.namelist() if n.startswith("Countries_")][0]
        (out_dir / cn).write_bytes(gz.read(cn))
        files.append(str(out_dir / cn))
    return {"files": files, "records": records, "notes": "BACI %s, Gravity %s" % (baci_v, grav_v)}
