"""Fetch climate-policy-radar-document-text: ClimatePolicyRadar/all-document-text-data (Hugging Face, gated, CC BY 4.0).

Parsed passage-level text of all documents in the Climate Policy Radar Navigator (national climate laws and policies,
UNFCCC submissions, multilateral climate fund project documents, litigation filings, reports). 50 parquet shards of
about 50-114 MB (about 3.7 GB). Gated "auto": a Hugging Face account must accept the terms on the dataset page, then
HF_TOKEN is sent as a Bearer header. Parquet is saved raw; parsing is a later stage.

fetch(out_dir, limit=None)
  limit=N    -> the first 8 MB of the first N parquet shards (a truncated parquet is not readable; the sample only proves
                access) plus the file listing with sizes
  limit=None -> every parquet shard, resumable
"""

import json
from pathlib import Path

from ofd import config, http

DS = "ClimatePolicyRadar/all-document-text-data"


def fetch(out_dir, limit=None):
    token = config.require("HF_TOKEN", "Hugging Face read token for an account that accepted the dataset terms (see manual_setup.steps)")
    hdr = {"Authorization": "Bearer " + token}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = http.get_json("https://huggingface.co/api/datasets/%s" % DS, params={"blobs": "true"}, headers=hdr)
    shards = [s for s in info["siblings"] if s["rfilename"].endswith(".parquet")]
    (out_dir / "listing.json").write_text(json.dumps([{"path": s["rfilename"], "size": s.get("size")} for s in shards]))
    files = [str(out_dir / "listing.json")]
    if limit is not None:
        shards = shards[:limit]
    for s in shards:
        dest = out_dir / s["rfilename"]
        if dest.exists():
            continue
        http.download(
            "https://huggingface.co/datasets/%s/resolve/main/%s" % (DS, s["rfilename"]),
            dest,
            headers=hdr,
            max_bytes=8_000_000 if limit is not None else None,
            timeout=900,
        )
        files.append(str(dest))
    return {"files": files[:50], "records": len(shards), "notes": "%d parquet shards" % len(shards)}
