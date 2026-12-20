"""Fetch bea-api: BEA data through the official API (free UserID key required).

Endpoint: https://apps.bea.gov/api/data?UserID=<key>&method=GetData&datasetname=<DS>&...&ResultFormat=JSON
Limits (BEA API guide): 100 requests/min, 100 MB/min, 30 errors/min. The helper throttles to ~5 req/s;
this fetcher adds a per-request pause so it stays under the per-minute caps.

Plan per dataset (parameter names from the BEA API user guide; table lists come from GETPARAMETERVALUES):
  NIPA, NIUnderlyingDetail   TableName x Frequency (A, Q, M) x Year=ALL
  FixedAssets                TableName x Year=ALL
  GDPbyIndustry              TableID x Industry=ALL x Frequency (A, Q) x Year=ALL
  InputOutput                TableID x Year=ALL
  Regional                   TableName x LineCode=ALL x GeoFips (STATE, COUNTY, MSA) x Year=ALL
  ITA, IIP                   Indicator/TypeOfInvestment x Area=ALL x Frequency x Year=ALL

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N GetData calls (NIPA first), plus the metadata calls
  limit=None -> every table of every dataset, one JSON file per call, resumable
"""

import json
import time
from pathlib import Path

from ofd import config, http

API = "https://apps.bea.gov/api/data"
HOW = "Free key: https://apps.bea.gov/API/signup/ (name and email, key is emailed). Add BEA_API_KEY=<key> to .env"

# dataset -> (parameter holding the table list, fixed extra parameters, list of param combos to iterate)
PLAN = [
    ("NIPA", "TableName", {"Year": "ALL"}, [{"Frequency": "A"}, {"Frequency": "Q"}, {"Frequency": "M"}]),
    ("NIUnderlyingDetail", "TableName", {"Year": "ALL"}, [{"Frequency": "A"}, {"Frequency": "Q"}, {"Frequency": "M"}]),
    ("FixedAssets", "TableName", {"Year": "ALL"}, [{}]),
    ("GDPbyIndustry", "TableID", {"Year": "ALL", "Industry": "ALL"}, [{"Frequency": "A"}, {"Frequency": "Q"}]),
    ("InputOutput", "TableID", {"Year": "ALL"}, [{}]),
    ("Regional", "TableName", {"Year": "ALL", "LineCode": "ALL"}, [{"GeoFips": "STATE"}, {"GeoFips": "COUNTY"}, {"GeoFips": "MSA"}]),
]


def call(key, **params):
    params.update({"UserID": key, "ResultFormat": "JSON"})
    time.sleep(0.7)  # ~85 requests/min
    data = http.get_json(API, params=params, timeout=180)
    err = (data.get("BEAAPI") or {}).get("Results", {})
    if isinstance(err, dict) and err.get("Error"):
        raise http.FetchError("BEA API error: %s" % json.dumps(err["Error"])[:300], url=API)
    return data


def tables(key, dataset, param):
    res = call(key, method="GETPARAMETERVALUES", datasetname=dataset, ParameterName=param)
    rows = res["BEAAPI"]["Results"].get("ParamValue", [])
    return [r.get("Key") or r.get("TableName") or r.get("TableID") for r in rows]


def fetch(out_dir, limit=None):
    key = config.require("BEA_API_KEY", HOW)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cats = call(key, method="GETDATASETLIST")
    (out_dir / "datasetlist.json").write_text(json.dumps(cats), encoding="utf-8")
    files, n = [str(out_dir / "datasetlist.json")], 0
    for dataset, param, fixed, combos in PLAN:
        ddir = out_dir / dataset
        ddir.mkdir(exist_ok=True)
        for t in tables(key, dataset, param):
            for combo in combos:
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "sample: %d GetData calls" % n}
                name = "_".join([t] + [str(v) for v in combo.values()]) + ".json"
                dest = ddir / name
                if not dest.exists():
                    q = dict(fixed)
                    q.update(combo)
                    q[param] = t
                    try:
                        data = call(key, method="GETDATA", datasetname=dataset, **q)
                    except http.FetchError as e:
                        # e.g. a table that has no monthly frequency: record it and carry on instead of aborting the run
                        with open(out_dir / "skipped.jsonl", "a", encoding="utf-8") as sk:
                            sk.write(json.dumps({"dataset": dataset, "query": q, "error": str(e)[:300]}) + "\n")
                        continue
                    dest.write_text(json.dumps(data), encoding="utf-8")
                files.append(str(dest))
                n += 1
    return {"files": files, "records": n, "notes": "%d GetData calls" % n}
