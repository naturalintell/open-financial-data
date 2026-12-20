"""Fetch cosmos-chain-governance-proposals: on-chain governance proposals (title, summary, metadata, tally) of Cosmos SDK chains.

Chain list: https://chains.cosmos.directory/ (mainnets). Proposals: the cosmos.directory REST proxy for each chain,
GET /<chain>/cosmos/gov/v1/proposals (fallback v1beta1) with pagination.key paging, 100 per page. Keyless.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N chains that have proposals (by proposal count), newest 100 proposals each
  limit=None -> every proposal of every responding chain, one jsonl per chain (resumable: finished chains skipped)
"""

import json
from pathlib import Path

from ofd import http

DIR = "https://chains.cosmos.directory/"
REST = "https://rest.cosmos.directory/%s/cosmos/gov/%s/proposals"


def _count(chain):
    for v in ("v1", "v1beta1"):
        try:
            d = http.get_json(REST % (chain, v), params={"pagination.limit": 1, "pagination.count_total": "true"}, timeout=25, retries=1)
            return v, int(d["pagination"]["total"])
        except Exception:
            continue
    return None, 0


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chains = [c["name"] for c in http.get_json(DIR)["chains"] if c.get("network_type") == "mainnet"]
    files, n = [], 0
    if limit is not None:
        chains = ["cosmoshub", "osmosis", "injective", "dydx", "akash", "stargaze", "juno", "axelar"][:limit]
    for chain in chains:
        dest = out_dir / (chain + ".jsonl")
        if limit is None and dest.exists():
            files.append(dest.name)
            continue
        v, total = _count(chain)
        if not v or not total:
            continue
        rows, key, complete = [], None, True
        while True:
            params = {"pagination.limit": 100, "pagination.reverse": "true"}
            if key:
                params["pagination.key"] = key
            try:
                d = http.get_json(REST % (chain, v), params=params, timeout=60)
            except http.FetchError:
                complete = False  # do not mark a half-paged chain as finished
                break
            for p in d.get("proposals", []):
                p["chain"] = chain
                rows.append(p)
            key = (d.get("pagination") or {}).get("next_key")
            if not key or limit is not None:
                break
        if not complete and limit is None:
            continue  # retry this chain on the next run
        with open(dest, "w", encoding="utf-8") as f:
            for p in rows:
                f.write(json.dumps(p, ensure_ascii=False) + "\n")
        files.append(dest.name)
        n += len(rows)
    return {"files": files, "records": n, "notes": "%d chains written, %d proposals" % (len(files), n)}
