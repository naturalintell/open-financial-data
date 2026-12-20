"""Fetch google-bigquery-public-blockchain-datasets: Google Cloud's public blockchain datasets in BigQuery.

Needs a Google Cloud OAuth access token (free; queries and table reads of bigquery-public-data are billed to or limited by the
caller's own project). Tables are read through the BigQuery REST API:
  GET https://bigquery.googleapis.com/bigquery/v2/projects/bigquery-public-data/datasets/{dataset}/tables/{table}/data?maxResults=1000&pageToken=
Datasets (dataset ids as published by Google): crypto_bitcoin, crypto_ethereum, crypto_solana_mainnet_us, crypto_aptos_mainnet_us,
goog_blockchain_{arbitrum_one,avalanche_mainnet,cronos_mainnet,ethereum_mainnet,optimism_mainnet,polygon_mainnet,tron_mainnet}_us,
aleo_blockchain, 0g_mainnet, mantra_mainnet (and base_mainnet in project base-data-pdp). The fetcher lists datasets and tables
and reads rows; for the full corpus use BigQuery extract jobs (EXPORT DATA to Parquet in your own GCS bucket) instead of row paging.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: table metadata (row counts and bytes) of every table in the datasets above, plus N pages
                (1000 rows each) of crypto_ethereum.token_transfers, crypto_bitcoin.blocks and crypto_ethereum.contracts
  limit=None -> table metadata plus tabledata.list paging of every table (practical only for small tables; see notes above)
"""

import json
from pathlib import Path

from ofd import config, http

BQ = "https://bigquery.googleapis.com/bigquery/v2/projects/bigquery-public-data/datasets/"
DATASETS = [
    "crypto_bitcoin",
    "crypto_ethereum",
    "crypto_solana_mainnet_us",
    "crypto_aptos_mainnet_us",
    "goog_blockchain_arbitrum_one_us",
    "goog_blockchain_avalanche_mainnet_us",
    "goog_blockchain_cronos_mainnet_us",
    "goog_blockchain_ethereum_mainnet_us",
    "goog_blockchain_optimism_mainnet_us",
    "goog_blockchain_polygon_mainnet_us",
    "goog_blockchain_tron_mainnet_us",
    "aleo_blockchain",
    "0g_mainnet",
    "mantra_mainnet",
]


def _hdr():
    token = config.require(
        "GCP_ACCESS_TOKEN", "Short-lived Google Cloud OAuth token: run `gcloud auth print-access-token` (see manual_setup steps)."
    )
    return {"Authorization": "Bearer " + token}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    h = _hdr()
    files, n = [], 0
    meta, errors = {}, {}
    for ds in DATASETS:
        try:
            tables = http.get_json(BQ + ds + "/tables", params={"maxResults": 1000}, headers=h).get("tables", [])
        except http.FetchError as e:
            errors[ds] = str(e)[:200]
            continue
        meta[ds] = {}
        for t in tables:
            tid = t["tableReference"]["tableId"]
            info = http.get_json(BQ + ds + "/tables/" + tid, headers=h)
            meta[ds][tid] = {
                "numRows": info.get("numRows"),
                "numBytes": info.get("numBytes"),
                "type": info.get("type"),
                "lastModifiedTime": info.get("lastModifiedTime"),
            }
    (out_dir / "table_metadata.json").write_text(json.dumps({"tables": meta, "errors": errors}, indent=1))
    files.append(str(out_dir / "table_metadata.json"))
    targets = [("crypto_ethereum", "token_transfers"), ("crypto_bitcoin", "blocks"), ("crypto_ethereum", "contracts")]
    if limit is None:
        # views cannot be read through tabledata.list
        targets = [(d, t) for d, ts in meta.items() for t, m in ts.items() if m.get("type") == "TABLE"]
    for ds, tid in targets:
        dest = out_dir / ds / (tid + ".jsonl")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if limit is None and dest.exists() and (out_dir / ds / (tid + ".done")).exists():
            files.append(str(dest))
            continue  # resumable: finished tables are skipped
        token, pages = None, 0
        with open(dest, "w", encoding="utf-8") as fh:
            while True:
                params = {"maxResults": 1000}
                if token:
                    params["pageToken"] = token
                r = http.get_json(BQ + ds + "/tables/" + tid + "/data", params=params, headers=h)
                for row in r.get("rows", []):
                    fh.write(json.dumps(row, separators=(",", ":")) + "\n")
                    n += 1
                pages += 1
                token = r.get("pageToken")
                if not token or (limit is not None and pages >= max(1, limit)):
                    break
        if limit is None:
            (out_dir / ds / (tid + ".done")).write_text("")
        files.append(str(dest))
    return {"files": files[:200], "records": n, "notes": "%d rows" % n}
