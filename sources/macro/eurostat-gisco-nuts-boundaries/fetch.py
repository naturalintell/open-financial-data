"""Fetch eurostat-gisco-nuts-boundaries: Eurostat GISCO NUTS and LAU reference data plus TERCET postcode-to-NUTS tables.

GISCO distribution service (keyless static files):
  https://gisco-services.ec.europa.eu/distribution/v2/nuts/csv/NUTS_AT_<year>.csv   NUTS codes, names, mountain/urban/coastal
                                                                                      typology for each NUTS vintage 2003-2024
  https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_20M_<year>_4326.geojson   region boundaries
  https://gisco-services.ec.europa.eu/distribution/v2/lau/csv/LAU_RG_01M_<year>_4326.csv   ~100k local administrative units
                                                                                          with population and area
  https://gisco-services.ec.europa.eu/tercet/NUTS-2021/pc2020_<CC>_NUTS-2021_v1.0.zip     postcode -> NUTS3 (TERCET)
  https://gisco-services.ec.europa.eu/tercet/NUTS-2024/pc2025_<CC>_NUTS-2024_v1.0.zip
Countries whose national postcode data is not licensed for redistribution return the TERCET single-page app instead of a
zip (checked by the 'PK' magic bytes) and are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: NUTS_AT 2024 (first N rows), NUTS_RG_20M 2024 geojson (first ~N*1000 bytes), LAU 2024
                (first N rows) and the TERCET postcode tables of the first 3 countries that serve one
  limit=None -> every NUTS_AT csv, NUTS_RG_20M geojson for every vintage, LAU csv per year, and every available TERCET
                country table for both NUTS vintages; resumable (existing files skipped)
"""

import io
import re
import zipfile
from pathlib import Path

from ofd import http

G = "https://gisco-services.ec.europa.eu/"
NUTS_YEARS = ["2003", "2006", "2010", "2013", "2016", "2021", "2024"]
CC = [
    "AT",
    "BE",
    "BG",
    "CH",
    "CY",
    "CZ",
    "DE",
    "DK",
    "EE",
    "EL",
    "ES",
    "FI",
    "FR",
    "HR",
    "HU",
    "IE",
    "IS",
    "IT",
    "LI",
    "LT",
    "LU",
    "LV",
    "ME",
    "MK",
    "MT",
    "NL",
    "NO",
    "PL",
    "PT",
    "RO",
    "RS",
    "SE",
    "SI",
    "SK",
    "TR",
    "UK",
]
TERCET = [("NUTS-2021", "pc2020_%s_NUTS-2021_v1.0.zip"), ("NUTS-2024", "pc2025_%s_NUTS-2024_v1.0.zip")]


def _cut(text, limit, per_line=True):
    return "\n".join(text.split("\n")[: limit + 1]) + "\n"


def _tercet(out_dir, nuts, pattern, cc, limit):
    url = "%stercet/%s/%s" % (G, nuts, pattern % cc)
    dest = out_dir / ("tercet_%s_%s.csv" % (nuts, cc))
    if dest.exists() and limit is None:
        return str(dest), None
    try:
        raw = http.get(url, retries=1).content
    except http.FetchError:
        return None, 0
    if raw[:2] != b"PK":
        return None, 0  # single-page-app fallback: no table for this country
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        text = zf.read(zf.namelist()[0]).decode("utf-8-sig", errors="replace")
    if limit is not None:
        text = _cut(text, limit)
    dest.write_text(text, encoding="utf-8")
    return str(dest), max(0, len(text.splitlines()) - 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    nuts_years = NUTS_YEARS[-1:] if limit is not None else NUTS_YEARS
    for y in nuts_years:
        for sub, name in (("csv", "NUTS_AT_%s.csv" % y), ("geojson", "NUTS_RG_20M_%s_4326.geojson" % y)):
            dest = out_dir / name
            url = "%sdistribution/v2/nuts/%s/%s" % (G, sub, name)
            if limit is not None:
                raw = http.get(url, max_bytes=max(3000, limit * (300 if sub == "csv" else 1500))).content
                text = raw.decode("utf-8-sig", errors="replace")
                text = _cut(text, limit) if sub == "csv" else text[: text.rfind("}") + 1]
                dest.write_text(text, encoding="utf-8")
            elif not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
    lau_years = ["2024"] if limit is not None else sorted(set(re.findall(r"lau-(\d{4})-files", http.get_text(G + "distribution/v2/lau/"))))
    for y in lau_years:
        name = "LAU_RG_01M_%s_4326.csv" % y
        dest = out_dir / name
        url = "%sdistribution/v2/lau/csv/%s" % (G, name)
        try:
            if limit is not None:
                dest.write_text(
                    _cut(http.get(url, max_bytes=max(3000, limit * 120)).content.decode("utf-8-sig", "replace"), limit), encoding="utf-8"
                )
            elif not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
        except http.FetchError:
            continue
    got = 0
    for nuts, pattern in TERCET:
        for cc in CC:
            path, n = _tercet(out_dir, nuts, pattern, cc, limit)
            if path:
                files.append(path)
                rows += n or 0
                got += 1
            if limit is not None and got >= 3:
                break
        if limit is not None and got >= 3:
            break
    return {"files": files, "records": rows, "notes": "%d TERCET tables, %d NUTS vintages" % (got, len(nuts_years))}
