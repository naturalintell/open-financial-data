"""Fetch legiscan-bulk-datasets: LegiScan weekly bulk datasets (one ZIP per state legislative session).

LegiScan API (https://api.legiscan.com/, free key in LEGISCAN_API_KEY):
  op=getDatasetList            every available dataset: state, session, dataset_hash, dataset_date, dataset_size, access_key
  op=getDataset&id=<session_id>&access_key=<access_key>   JSON with the ZIP base64-encoded in "dataset.zip"
Each ZIP holds bill/*.json (title, description, status, sponsors, history, votes summary, texts list, amendments, supplements),
vote/*.json (roll calls with each legislator's vote), people/*.json (legislators with ids, party, committee, OpenSecrets/VoteSmart ids).
Bill TEXT is not in the ZIP (getBillText per doc id), only metadata and links.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N smallest current datasets
  limit=None -> every dataset in the list, skipped when the saved dataset_hash is unchanged
"""

import base64
import json
from pathlib import Path

from ofd import config, http

API = "https://api.legiscan.com/"


def fetch(out_dir, limit=None):
    key = config.require(
        "LEGISCAN_API_KEY", "Free key: create a LegiScan account at https://legiscan.com/legiscan then see 'API' in your account."
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    lst = http.get_json(API, params={"key": key, "op": "getDatasetList"})
    if lst.get("status") != "OK":
        raise RuntimeError("LegiScan error: %s" % json.dumps(lst)[:200])
    datasets = lst["datasetlist"]
    (out_dir / "datasetlist.json").write_text(json.dumps(datasets, ensure_ascii=False), encoding="utf-8")
    if limit is not None:
        datasets = sorted(datasets, key=lambda d: d.get("dataset_size", 0))[:limit]
    files = [str(out_dir / "datasetlist.json")]
    for d in datasets:
        dest = out_dir / ("%s_%s_%s.zip" % (d["state_id"], d["session_id"], d["dataset_hash"][:8]))
        if not dest.exists():
            r = http.get_json(
                API, params={"key": key, "op": "getDataset", "id": d["session_id"], "access_key": d["access_key"]}, timeout=300
            )
            dest.write_bytes(base64.b64decode(r["dataset"]["zip"]))
        files.append(str(dest))
    return {"files": files, "records": len(datasets), "notes": "one ZIP per session"}
