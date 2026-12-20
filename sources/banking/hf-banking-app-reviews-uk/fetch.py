"""Fetch hf-banking-app-reviews-uk from the Hugging Face datasets-server /rows API (keyless, 100 rows per call).

limit=N    -> first N rows (rounded up to whole pages) at evenly spread offsets
limit=None -> the single 56 MB parquet file df_final.parquet (no parquet reader in the standard library,
              so it is kept raw); reviews are in the review_text and reply_text columns
"""

import json
from pathlib import Path

from ofd import http

DATASET = "pcatarino88/banking-app-reviews-data"
API = "https://datasets-server.huggingface.co/rows"
PAGE = 100


def _page(offset):
    return http.get_json(API, params={"dataset": DATASET, "config": "default", "split": "train", "offset": offset, "length": PAGE})


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "df_final.parquet"
        http.download("https://huggingface.co/datasets/%s/resolve/main/df_final.parquet" % DATASET, dest)
        return {"files": [str(dest)], "records": 704121, "notes": "raw parquet"}
    first = _page(0)
    total = first["num_rows_total"]
    n = max(1, -(-limit // PAGE))
    step = max(PAGE, (total // n) // PAGE * PAGE)
    offsets = [i * step for i in range(n)]
    files, rows = [], 0
    for off in offsets:
        dest = out_dir / f"rows_{off:09d}.jsonl"
        if dest.exists():
            continue
        data = first if off == 0 else _page(off)
        with open(dest, "w") as f:
            for r in data["rows"]:
                f.write(json.dumps(r["row"], ensure_ascii=False) + "\n")
                rows += 1
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": f"{total} rows in the dataset"}
