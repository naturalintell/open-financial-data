"""Fetch pes2o-hf: peS2o v2, 39M cleaned open-access papers (S2ORC full text plus S2AG abstracts) on Hugging Face.

Source: https://huggingface.co/datasets/allenai/peS2o (ODC-By, not gated, no token needed). Files data/v2/*.json.gz:
20 train shards + 2 validation shards, each line {"id", "source" (s2orc|s2ag), "text", "created", "added", "version"}.
(data/v3 is a newer 120 GB release in .zst, which the standard library cannot decompress; v2 is used so that the
fetch stays stdlib-only. The same ids work for v3 with a zstd tool.)
fetch(out_dir, limit=None)
  limit=N    -> sample: first 4 MB of train shard 0 via HTTP Range, decompressed, first N documents kept
  limit=None -> all 22 v2 shards (~87 GB gzip), resumable (finished files skipped)
Documents carry no field-of-study label: cut economics, finance, business and law by joining the Semantic Scholar corpus
id to semantic-scholar-s2orc / openalex metadata.
"""

import json
import zlib
from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/allenai/peS2o/resolve/main/data/v2/"
SHARDS = ["train-%05d-of-00020.json.gz" % i for i in range(20)] + ["validation-%05d-of-00002.json.gz" % i for i in range(2)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        files = []
        for name in SHARDS:
            dest = out_dir / name
            if not dest.exists():
                http.download(BASE + name, str(dest), timeout=600)
            files.append(str(dest))
        return {"files": files, "records": None, "notes": "22 gzip shards of peS2o v2"}
    raw = http.get(BASE + SHARDS[0], max_bytes=4_000_000).content
    text = zlib.decompressobj(31).decompress(raw).decode("utf-8", errors="replace")
    lines = [ln for ln in text.split("\n")[:-1] if ln.startswith("{")][:limit]
    out = out_dir / "sample.jsonl"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    kinds = {}
    for ln in lines:
        k = json.loads(ln).get("source")
        kinds[k] = kinds.get(k, 0) + 1
    return {"files": [str(out)], "records": len(lines), "notes": "sample of shard 0, sources %s" % kinds}
