"""Fetch ecb-investment-fund-statistics: ECB IVF dataflow (euro-area investment fund balance sheets, flows, by fund type).

SDMX 2.1 REST, keyless: https://data-api.ecb.europa.eu/service/data/IVF/<key>?format=csvdata
Key = FREQ.REF_AREA.ADJUSTMENT.IVF_REP_SECTOR.IVF_ITEM.MATURITY_ORIG.DATA_TYPE.COUNT_AREA.BS_COUNT_SECTOR.CURRENCY_TRANS.BS_SUFFIX

fetch(out_dir, limit=None)
  limit=N    -> sample: N reporting areas (U2 euro area first), latest observation per series
  limit=None -> full history, one CSV per reporting area (resumable; ~80 MB per area, ~2 GB in total)
"""

from pathlib import Path

from ofd import http

BASE = "https://data-api.ecb.europa.eu/service/data/IVF/"
AREAS = [
    "U2",
    "AT",
    "BE",
    "BG",
    "CY",
    "CZ",
    "DE",
    "EE",
    "ES",
    "FI",
    "FR",
    "GR",
    "HR",
    "HU",
    "IE",
    "IT",
    "LT",
    "LU",
    "LV",
    "MT",
    "NL",
    "PL",
    "PT",
    "RO",
    "SI",
    "SK",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for area in AREAS[: (limit if limit else len(AREAS))]:
        key = ".%s" % area + "." * 9  # 11 dimensions: FREQ empty, area, 9 empties
        params = {"format": "csvdata", "detail": "dataonly"}
        if limit:
            params["lastNObservations"] = 1
        dest = out_dir / ("IVF_%s.csv" % area)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        url = BASE + key
        if limit is None:
            http.download(url + "?format=csvdata&detail=dataonly", dest, timeout=600)
        else:
            r = http.get(url, params=params, timeout=300)  # the ECB API needs about a minute for these queries
            dest.write_bytes(r.content)
        n = max(0, dest.read_bytes().count(b"\n") - 1)
        records += n
        files.append(str(dest))
    return {"files": files, "records": records, "notes": "areas: %d" % len(files)}
