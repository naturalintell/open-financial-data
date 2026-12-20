"""Fetch hf-cfpb-complaint-narratives: CFPB complaints that carry a consumer narrative, as mirrored on
Hugging Face (BEE-spoke-data/consumer-finance-complaints, config has-text, pulled Feb 2024, CC0).

limit=N    -> first N rows through the datasets-server /rows API (100 per call, keyless)
limit=None -> the three has-text parquet shards (about 925 MB), resumable; raw parquet is kept
              (no parquet reader in the standard library)
"""

import json
from pathlib import Path

from ofd import http

DATASET = "BEE-spoke-data/consumer-finance-complaints"
ROWS = "https://datasets-server.huggingface.co/rows"
SHARD = "https://huggingface.co/datasets/%s/resolve/main/has-text/train-%05d-of-00003.parquet"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        files = []
        for i in range(3):
            dest = out_dir / ("has-text-train-%05d-of-00003.parquet" % i)
            if not dest.exists():
                http.download(SHARD % (DATASET, i), dest)
            files.append(str(dest))
        return {"files": files, "records": 1689573, "notes": "raw parquet; 'Consumer complaint narrative' column holds the text"}
    files, rows, offset = [], 0, 0
    dest = out_dir / "has-text_rows.jsonl"
    with open(dest, "w") as f:
        while rows < limit:
            n = min(100, limit - rows)
            d = http.get_json(ROWS, params={"dataset": DATASET, "config": "has-text", "split": "train", "offset": offset, "length": n})
            for r in d["rows"]:
                f.write(json.dumps(r["row"], ensure_ascii=False) + "\n")
                rows += 1
            offset += n
            if not d["rows"]:
                break
    return {"files": [str(dest)], "records": rows, "notes": "first rows of the has-text config"}
