"""Fetch fineweb2-multilingual: FineWeb-2: cleaned, deduplicated multilingual Common Crawl text in 1000+ languages

Hugging Face dataset HuggingFaceFW/fineweb-2 (ODC-By 1.0), read through the keyless datasets-server for samples and through the
parquet shards (resolve URLs from the tree API) for the full run.

  rows API : https://datasets-server.huggingface.co/rows?dataset=HuggingFaceFW/fineweb-2&config=<cfg>&split=train&offset=<o>&length=100
  shards   : https://huggingface.co/api/datasets/HuggingFaceFW/fineweb-2/tree/main/data/<cfg>  (+ /resolve/main/<path>)

fetch(out_dir, limit=None)
  limit=N    -> N rows (as JSON lines) taken from 3 config(s) at several spread-out offsets, 100 rows per request.
  limit=None -> every parquet shard of the configs in CONFIGS, resumable (raw parquet kept; the collection run
                needs pyarrow to read it). Finance filtering is a downstream step (see source.json size.method).
"""

import json
from pathlib import Path

from ofd import http

DATASET = "HuggingFaceFW/fineweb-2"
CONFIGS = ["deu_Latn", "fra_Latn", "spa_Latn", "jpn_Jpan", "cmn_Hani", "rus_Cyrl", "por_Latn", "ita_Latn"]
ROWS = "https://datasets-server.huggingface.co/rows"


def _size(cfg):
    return http.get_json("https://datasets-server.huggingface.co/size", params={"dataset": DATASET, "config": cfg})["size"]["config"][
        "num_rows"
    ]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        per_cfg = max(100, limit // len(CONFIGS[:3]))
        for cfg in CONFIGS[:3]:
            total = _size(cfg)
            dest = out_dir / (cfg + ".sample.jsonl")
            with open(dest, "w") as f:
                got = 0
                for i in range(max(1, per_cfg // 100)):
                    off = (total // max(1, per_cfg // 100)) * i
                    d = http.get_json(ROWS, params={"dataset": DATASET, "config": cfg, "split": "train", "offset": off, "length": 100})
                    for r in d["rows"]:
                        f.write(json.dumps(r["row"], ensure_ascii=False) + "\n")
                        got += 1
            n += got
            files.append(str(dest))
        return {"files": files, "records": n, "notes": "%d rows from %d config(s) via the datasets-server" % (n, len(files))}
    for cfg in CONFIGS:
        tree = http.get_json("https://huggingface.co/api/datasets/%s/tree/main/data/%s" % (DATASET, cfg))
        for item in tree:
            if item.get("type") != "file" or not item["path"].endswith(".parquet"):
                continue
            dest = out_dir / item["path"]
            if dest.exists():
                continue
            http.download("https://huggingface.co/datasets/%s/resolve/main/%s" % (DATASET, item["path"]), dest, timeout=600)
            files.append(str(dest))
            n += 1
    return {"files": files[:50], "records": n, "notes": "%d parquet shards" % n}
