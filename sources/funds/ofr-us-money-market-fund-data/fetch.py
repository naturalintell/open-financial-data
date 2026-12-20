"""Fetch ofr-us-money-market-fund-data: OFR "U.S. Money Market Fund Data Release" (dataset mmf).

Monthly aggregates derived from SEC Form N-MFP: total assets, holdings by asset type, maturity, WAM/WAL,
liquidity, by fund category (prime, government, tax-exempt). Keyless JSON API of the OFR.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: metadata for N mnemonics (full dataset call is a single small request anyway)
  limit=None -> all mnemonics of the dataset plus the dataset time series
"""

import json
from pathlib import Path

from ofd import http

API = "https://data.financialresearch.gov/v1"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    mnemonics = http.get_json(API + "/metadata/mnemonics", params={"dataset": "mmf"})
    data = http.get_json(API + "/series/dataset", params={"dataset": "mmf"})
    series = data.get("timeseries", {})
    keys = sorted(series)
    if limit is not None:
        keys = keys[:limit]
    (out_dir / "mnemonics.json").write_text(json.dumps(mnemonics, indent=1), encoding="utf-8")
    n = 0
    with open(out_dir / "mmf_series.jsonl", "w", encoding="utf-8") as fh:
        for k in keys:
            ts = series[k]["timeseries"]["aggregation"]
            fh.write(json.dumps({"mnemonic": k, "observations": ts}) + "\n")
            n += len(ts)
    return {
        "files": [str(out_dir / "mnemonics.json"), str(out_dir / "mmf_series.jsonl")],
        "records": n,
        "notes": "%d series, %d observations; dataset %s" % (len(keys), n, data.get("long_name")),
    }
