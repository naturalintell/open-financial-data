"""Fetch norges-bank-data-api: Norges Bank open data (SDMX REST at data.norges-bank.no/api).

  GET /api/dataflow/NB?format=sdmx-json                         -> list of ~24 dataflows
  GET /api/data/{flow}?format=sdmx-csv&startPeriod=1900-01-01   -> whole dataflow as labelled SDMX-CSV
Flows include policy rate (IR), key policy rate announcements, exchange rates (EXR), money market (MONEY_MARKET),
liquidity, F-auctions, government securities primary/secondary market, zero-coupon and generic yields, swaps,
settlement statistics, regional network. Keyless; no documented rate limit.

fetch(out_dir, limit=None)
  limit=N    -> dataflow list plus the first N dataflows (smallest first), each truncated to 2 MB
  limit=None -> every dataflow complete (about 1.2 GB; MONEY_MARKET alone is ~870 MB); resumable per flow
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://data.norges-bank.no/api"
SAMPLE_BYTES = 2_000_000
# approximate full sizes in bytes (measured), used only to order sample mode small-first
ORDER = ["IR", "ANN_KPRA", "GOVT_GENERIC_RATES", "FAUCTION", "SHORT_RATES", "EXR", "GOVT_SECONDARY_MARKET", "MONEY_MARKET"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    meta = http.get_json(BASE + "/dataflow/NB", params={"format": "sdmx-json"})
    flows = [{"id": f["id"], "name": f.get("name")} for f in meta["data"]["dataflows"]]
    (out_dir / "dataflows.json").write_text(json.dumps(flows, indent=1), encoding="utf-8")
    ids = [f["id"] for f in flows]
    if limit is not None:
        ids = [i for i in ORDER if i in ids][:limit]
    files = [str(out_dir / "dataflows.json")]
    rows = 0
    skipped = []
    for fid in ids:
        dest = out_dir / "data" / (fid + (".csv" if limit is None else ".sample.csv"))
        if not dest.exists():
            try:
                http.download(
                    BASE + "/data/" + fid,
                    dest,
                    params={"format": "sdmx-csv", "startPeriod": "1900-01-01"},
                    max_bytes=SAMPLE_BYTES if limit is not None else None,
                    timeout=600,
                )
            except http.FetchError as e:
                if e.status == 404:  # flow exists in the catalogue but holds no data (e.g. LENDINGSURVEY)
                    skipped.append(fid)
                    continue
                raise
        files.append(str(dest))
        with open(dest, "rb") as fh:
            rows += max(0, sum(1 for _ in fh) - 1)
    return {"files": files, "records": rows, "notes": "flows without data: %s" % (skipped or "none")}
