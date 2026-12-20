"""Fetch hf-mnbvc-china-annual-reports: MNBVC co_ann_report (Chinese listed-company annual report text).

Hugging Face dataset liwu/MNBVC, folder co_ann_report/20230125/ : 50 shards N.jsonl.gz (~137 MB each).
Each JSONL line is one annual report (file name like 002534_2021.txt): "text" is a JSON string holding a list of
paragraph objects (行号, 是否重复, 是否跨文件重复, md5, 内容) and "meta" is JSON with 文件名, 段落数, 去重段落数.

fetch(out_dir, limit=None)
  limit=N    -> shard 0 only, first ~N MB of the gzip (default 8 MB), saved as a truncated .jsonl.gz
                (a truncated gzip still streams: read it with zlib.decompressobj(31))
  limit=None -> every shard, resumable (existing complete files skipped)
"""

import json
from pathlib import Path

from ofd import http

REPO = "liwu/MNBVC"
PREFIX = "co_ann_report/20230125"
API = "https://huggingface.co/api/datasets/%s/tree/main/%s" % (REPO, PREFIX)
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def list_files():
    return [e for e in http.get_json(API) if e.get("type") == "file" and e["path"].endswith(".jsonl.gz")]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(list_files(), key=lambda e: int(Path(e["path"]).name.split(".")[0]))
    man = out_dir / "manifest.jsonl"
    with open(man, "w", encoding="utf-8") as fh:
        for e in files:
            fh.write(json.dumps({"path": e["path"], "size": e.get("size")}) + "\n")
    got = [str(man)]
    if limit is not None:
        files = files[:1]
    for e in files:
        dest = out_dir / Path(e["path"]).name
        if limit is not None:
            http.download(RESOLVE + e["path"], dest, max_bytes=max(1, int(limit)) * 1_000_000 if limit else 8_000_000)
        else:
            if dest.exists() and dest.stat().st_size == e.get("size"):
                got.append(str(dest))
                continue
            http.download(RESOLVE + e["path"], dest)
        got.append(str(dest))
    return {
        "files": got,
        "records": len(files),
        "notes": "manifest of %d shards; downloaded %d (sample = truncated gzip of shard 0, limit = MB)" % (len(list_files()), len(files)),
    }
