"""Fetch korea-precedents-hf-law-go-kr: all 171,599 Korean court precedents from law.go.kr, as Parquet shards.

Hugging Face dataset joonhok-exo-ai/korean_law_open_data_precedents (snapshot of the Ministry of Government
Legislation open API, October 2026): Supreme Court 89,687, National Tax Service tax-tribunal/court cases 49,891,
workers' compensation 29,075, local-tax cases 2,946. Keyless; 5 Parquet shards of 40,000 rows plus removed_ids.csv.

fetch(out_dir, limit=None)
  limit=N    -> the dataset card plus a prefix (first ~N MB, default 6 MB) of the NTS-source shard via HTTP Range,
                saved as a truncated .parquet sample; plus N rows through the datasets-server /rows API
                for the tax-source records, written as JSONL (the readable sample)
  limit=None -> the 5 Parquet shards and removed_ids.csv, resumable
"""

import json
import time
from pathlib import Path

from ofd import http

DS = "joonhok-exo-ai/korean_law_open_data_precedents"
BASE = "https://huggingface.co/datasets/%s/resolve/main/" % DS
SHARDS = ["data/train-%05d-of-00005.parquet" % i for i in range(5)]
ROWS = "https://datasets-server.huggingface.co/rows"
# rows 89,700-118,000 are 국세법령정보시스템 (tax) cases (probed live); offset 130,000 is already workers' comp
TAX_OFFSET = 100000


def _rows(off, length):
    """datasets-server rate-limits shared IPs (HTTP 429): back off and retry."""
    for attempt in range(3):
        try:
            return http.get_json(ROWS, params={"dataset": DS, "config": "default", "split": "train", "offset": off, "length": length})
        except http.FetchError as e:
            if e.status != 429 or attempt == 2:
                raise
            time.sleep(10)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    readme = out_dir / "README.md"
    http.download(BASE + "README.md", readme)
    files.append(str(readme))
    if limit is not None:
        out = out_dir / "precedents_sample.jsonl"
        got, off = 0, TAX_OFFSET
        try:
            with open(out, "w", encoding="utf-8") as fh:
                while got < limit:
                    step = min(100, limit - got)
                    rows = _rows(off, step).get("rows") or []
                    if not rows:
                        break
                    for r in rows:
                        fh.write(json.dumps(r["row"], ensure_ascii=False) + "\n")
                        got += 1
                    off += len(rows)
            files.append(str(out))
            return {"files": files, "records": got, "notes": "rows from the datasets-server API (tax cases region)"}
        except http.FetchError:
            # datasets-server throttles shared IPs (429): fall back to a ranged prefix of the real bulk shard,
            # which proves the same file route the full run uses (a truncated Parquet needs pyarrow to read).
            out.unlink(missing_ok=True) if hasattr(out, "unlink") else None
            part = out_dir / "train-00004-of-00005.prefix.parquet"
            http.download(BASE + SHARDS[4], part, max_bytes=3_000_000, resume=False)
            files.append(str(part))
            return {"files": files, "records": 0, "notes": "datasets-server rate limited; saved a 3 MB prefix of shard 4 instead"}
    for rel in SHARDS + ["removed_ids.csv"]:
        dest = out_dir / Path(rel).name
        if not dest.exists():
            http.download(BASE + rel, dest)
        files.append(str(dest))
    return {"files": files, "records": 171599, "notes": "5 Parquet shards (about 530 MB) + removed_ids.csv"}
