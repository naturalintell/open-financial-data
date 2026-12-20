"""Fetch kensho-spgispeech: Kensho SPGISpeech (5,000 h of S&P earnings-call audio with formatted transcripts).

The repo kensho/spgispeech on Hugging Face is gated: a person must accept the user agreement and create a read
token (HF_TOKEN). Data are parquet shards (columns audio, transcript, wav_filename) in configs L, M, S.

fetch(out_dir, limit=None)
  limit=N    -> first N shards of config L (each shard truncated to 8 MB so a sample stays small)
  limit=None -> every shard of config L (train + test), resumable
Reading the transcript column needs pyarrow later; this fetcher stores the raw parquet only.
"""

import json
from pathlib import Path

from ofd import config, http

REPO = "kensho/spgispeech"
CONFIG = "L"


def fetch(out_dir, limit=None):
    token = config.require(
        "HF_TOKEN",
        "Free Hugging Face read token with access granted to kensho/spgispeech: https://huggingface.co/datasets/kensho/spgispeech",
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hdr = {"Authorization": "Bearer " + token}
    tree = http.get_json("https://huggingface.co/api/datasets/%s/tree/main/%s" % (REPO, CONFIG), headers=hdr)
    shards = sorted(t["path"] for t in tree if t.get("type") == "file" and t["path"].endswith(".parquet"))
    (out_dir / "files.json").write_text(json.dumps(tree), encoding="utf-8")
    if limit is not None:
        shards = shards[:limit]
    files = [str(out_dir / "files.json")]
    for p in shards:
        dest = out_dir / p
        if dest.exists() and dest.stat().st_size > 0:
            files.append(str(dest))
            continue
        http.download(
            "https://huggingface.co/datasets/%s/resolve/main/%s" % (REPO, p),
            dest,
            headers=hdr,
            max_bytes=8_000_000 if limit is not None else None,
        )
        files.append(str(dest))
    return {"files": files, "records": len(shards), "notes": "%d parquet shards of config %s" % (len(shards), CONFIG)}
