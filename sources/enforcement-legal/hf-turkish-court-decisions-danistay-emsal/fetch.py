"""Fetch hf-turkish-court-decisions-danistay-emsal: Turkish Council of State, UYAP Emsal and Constitutional Court decisions.

Hugging Face dataset Gyrevortex/turkish-court-decisions (CC0-1.0): 11M full-text decisions as parquet, compiled from the
public search systems of Danistay, UYAP Emsal, AYM (Yargitay is in the same repo and is deliberately not fetched here).
  rows API   https://datasets-server.huggingface.co/rows?dataset=Gyrevortex/turkish-court-decisions&config=<cfg>&split=train
  raw files  https://huggingface.co/datasets/Gyrevortex/turkish-court-decisions/resolve/main/data/<cfg>/train-0000N-of-0000M.parquet

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N rows of each config (danistay, emsal, aym_norm) from datasets-server, spread over the
                config with a page every STRIDE rows, written as rows_<cfg>.jsonl (full text in field `text`)
  limit=None -> the same row sample plus every parquet file of the three configs (about 1.1 GB), resumable
Parquet needs pyarrow to read; this fetcher only saves the raw files.
"""

import json
import time
from pathlib import Path

from ofd import http

REPO = "Gyrevortex/turkish-court-decisions"
DS = "https://datasets-server.huggingface.co/rows"
TREE = "https://huggingface.co/api/datasets/%s/tree/main?recursive=true" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/%s"
# Yargitay (9.8M decisions, mostly criminal chambers and individuals' disputes) is not part of this source.
CONFIGS = {"danistay": 386608, "emsal": 815702, "aym_norm": 5563}
PAGE = 30
STRIDE = 20000  # distance between sampled pages so the sample is not one court's run of consecutive decisions


def _rows(cfg, offset, length):
    for attempt in range(4):
        try:
            return http.get_json(DS, params={"dataset": REPO, "config": cfg, "split": "train", "offset": offset, "length": length})
        except http.FetchError as e:
            if e.status != 429 or attempt == 3:
                raise
            time.sleep(8 * (attempt + 1))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = limit if limit is not None else 60
    files, records = [], 0
    for cfg, total in CONFIGS.items():
        path = out_dir / ("rows_%s.jsonl" % cfg)
        got, offset = 0, 0
        with open(path, "w", encoding="utf-8") as fh:
            while got < n and offset < total:
                page = _rows(cfg, offset, min(PAGE, n - got))
                for r in page.get("rows") or []:
                    fh.write(json.dumps(r["row"], ensure_ascii=False) + "\n")
                    got += 1
                offset += STRIDE if total > STRIDE * 3 else PAGE
        files.append(str(path))
        records += got
    if limit is None:
        tree = http.get_json(TREE)
        for t in tree:
            p = t.get("path", "")
            if t.get("type") == "file" and p.endswith(".parquet") and p.split("/")[1] in CONFIGS:
                dest = out_dir / p
                dest.parent.mkdir(parents=True, exist_ok=True)
                size = int((t.get("lfs") or {}).get("size") or t.get("size") or 0)
                if dest.exists() and dest.stat().st_size == size:
                    continue
                http.download(RESOLVE % (REPO, p), dest, retries=2)
                files.append(str(dest))
    return {
        "files": files,
        "records": records,
        "notes": "rows via datasets-server, one page of %d every %d rows per config" % (PAGE, STRIDE),
    }
