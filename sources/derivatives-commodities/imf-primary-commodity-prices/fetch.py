"""Fetch imf-primary-commodity-prices: IMF Primary Commodity Price System (PCPS) via the IMF SDMX API.

The PCPS holds monthly, quarterly and annual prices and price indices for about 70 fuel and non-fuel commodities
(crude oil, natural gas, coal, metals, grains, oils, softs, meat, fertilizer, fish) from 1980, plus the IMF commodity
group indices. The IMF's keyless SDMX 2.1 API serves the whole dataflow:
  https://api.imf.org/external/sdmx/2.1/data/IMF.RES,PCPS/all            (SDMX-JSON when Accept: application/json)
  https://api.imf.org/external/sdmx/2.1/dataflow/IMF.RES/PCPS?references=all   (structure: codelists for commodity, unit, frequency)
  https://api.imf.org/external/sdmx/2.1/datastructure/IMF.RES/DSD_PCPS/latest?references=all
The older www.imf.org/en/Research/commodity-prices Excel pages and dataservices.imf.org sit behind a bot wall or are
retired; the api.imf.org host answers plain HTTP clients.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the structure files plus the first N series keys of the data (N=0 treated as all)
  limit=None -> the full dataset as one 11 MB JSON plus the structure XML
"""

import json
from pathlib import Path

from ofd import http

API = "https://api.imf.org/external/sdmx/2.1/"
HDR = {"Accept": "application/json"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name, path in (("pcps_dsd.xml", "datastructure/IMF.RES/DSD_PCPS/latest?references=all"),):
        dest = out_dir / name
        r = http.get(API + path, retries=3, timeout=120, headers={"Accept": "application/xml"})
        dest.write_bytes(r.content)
        files.append(str(dest))
    r = http.get(API + "data/IMF.RES,PCPS/all", headers=HDR, retries=3, timeout=300)
    doc = json.loads(r.content)
    series = doc["data"]["dataSets"][0]["series"] if "data" in doc else doc["dataSets"][0]["series"]
    n_series = len(series)
    n_obs = sum(len(s["observations"]) for s in series.values())
    if limit:  # keep the structure block and the first N series only
        ds = doc["data"]["dataSets"][0] if "data" in doc else doc["dataSets"][0]
        ds["series"] = dict(list(series.items())[:limit])
    dest = out_dir / "pcps_data.json"
    dest.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    files.append(str(dest))
    return {
        "files": files,
        "records": n_obs,
        "notes": "%d series, %d observations in the full dataflow; file holds %s" % (n_series, n_obs, limit or "all"),
    }
