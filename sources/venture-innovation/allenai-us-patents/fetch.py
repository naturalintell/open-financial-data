"""Fetch allenai-us-patents: Ai2's cleaned text of about 7.9M US patent grants and applications (1976-2025)
as Parquet (title + abstract + specification per document), from the keyless Hugging Face dataset
allenai/us-patents (ODC-By; the text comes from USPTO via PatentsView).

Listing: https://huggingface.co/api/datasets/allenai/us-patents/tree/main?recursive=true
Files:   https://huggingface.co/datasets/allenai/us-patents/resolve/main/train/part_NNNN.parquet (112 files,
         460 MB - 1.2 GB each) and valid/ (2 files). Row/size stats: datasets-server.huggingface.co/size.

Parquet is saved as-is (the standard library cannot read it; parse later with pyarrow or DuckDB).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README.md, the datasets-server size stats, and the first ~N MB of the smallest
                parquet file (a truncated Parquet file: footer missing, so it proves reachability and
                format, not row content; every file is 460 MB+ so a readable sample would be too large)
  limit=None -> every parquet file under train/ and valid/ (about 124 GB, resumable: existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

REPO = "allenai/us-patents"
TREE = "https://huggingface.co/api/datasets/%s/tree/main" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
SIZE = "https://datasets-server.huggingface.co/size?dataset=" + REPO


def _files():
    entries = http.get_json(TREE, params={"recursive": "true"})
    return sorted((e for e in entries if e.get("type") == "file" and e["path"].endswith(".parquet")), key=lambda e: e["path"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _files()
    if not files:
        raise http.FetchError("no parquet files listed for %s" % REPO)
    if limit is not None:
        readme = out_dir / "README.md"
        readme.write_bytes(http.get(RESOLVE + "README.md").content)
        stats = out_dir / "size_stats.json"
        stats.write_text(json.dumps(http.get_json(SIZE)), encoding="utf-8")
        smallest = min(files, key=lambda e: e["size"])
        head = http.get(RESOLVE + smallest["path"], max_bytes=max(1, limit) * 1_000_000).content
        if head[:4] != b"PAR1":
            raise http.FetchError("not a parquet stream: %r" % head[:8])
        dest = out_dir / (Path(smallest["path"]).name + ".head")
        dest.write_bytes(head)
        return {
            "files": [str(readme), str(stats), str(dest)],
            "records": 0,
            "notes": "README, size stats, and %d MB head of %s (%d files, %.1f GB in the dataset)"
            % (len(head) // 1_000_000, smallest["path"], len(files), sum(e["size"] for e in files) / 1e9),
        }
    out, total = [], 0
    for e in files:
        dest = out_dir / e["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            http.download(RESOLVE + e["path"], dest, timeout=600)
        out.append(str(dest))
        total += e["size"]
    return {"files": out[:20], "records": 0, "notes": "%d parquet files, %.1f GB" % (len(out), total / 1e9)}
