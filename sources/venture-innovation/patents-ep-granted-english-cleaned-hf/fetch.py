"""Fetch patents-ep-granted-english-cleaned-hf: description and first claim of English-language European
patents (EP B documents) granted 2024-09-04 to 2025-09-04, extracted from EPO XML, lightly cleaned (tables, figures,
citations and numbers replaced by placeholder tokens) and published on Hugging Face as
mhurhangee/ep-patents-coarse-cleaned (MIT, 8 parquet shards, 73,986 documents, 3.5 GB of text).

Files: https://huggingface.co/datasets/mhurhangee/ep-patents-coarse-cleaned/resolve/main/data/train-0000N-of-00008.parquet
Listing: https://huggingface.co/api/datasets/mhurhangee/ep-patents-coarse-cleaned/tree/main/data

fetch(out_dir, limit=None)
  limit=N    -> sample mode: footer of shard 0 by Range request, first data page(s) of the description and
                claim1 columns decoded with a small pure-Python Parquet/Snappy reader; first N documents to sample.jsonl
  limit=None -> all 8 parquet shards saved as-is (about 1.25 GB), resumable
"""

import json
from pathlib import Path

from ofd import http
from ofd.kit import parquet

REPO = "mhurhangee/ep-patents-coarse-cleaned"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/data" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def _files():
    try:
        e = http.get_json(TREE)
        names = sorted(x["path"] for x in e if x.get("type") == "file" and x["path"].endswith(".parquet"))
        if names:
            return names
    except http.FetchError:
        pass
    return ["data/train-%05d-of-00008.parquet" % i for i in range(8)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = _files()
    if limit is not None:
        url = RESOLVE + names[0]
        get = parquet.range_reader(url, identity=True)
        meta = parquet.read_footer(get, parquet.remote_size(url), tail_bytes=8)
        cols = {k: parquet.first_values(parquet.read_column(get, meta, 0, k, max_bytes=17_000_000)) for k in ("description", "claim1")}
        k = min(limit, *(len(v) for v in cols.values()))
        dest = out_dir / "sample.jsonl"
        with open(dest, "w", encoding="utf-8") as fh:
            for i in range(k):
                fh.write(
                    json.dumps(
                        {f: (v[i].decode("utf-8", "replace") if v[i] is not None else None) for f, v in cols.items()}, ensure_ascii=False
                    )
                    + "\n"
                )
        return {
            "files": [str(dest)],
            "records": k,
            "notes": "first %d rows of %s (%d rows in the shard, %d shards)" % (k, names[0], meta[3], len(names)),
        }
    out = []
    for nme in names:
        dest = out_dir / nme
        if not dest.exists():
            http.download(RESOLVE + nme, dest, timeout=600)
        out.append(str(dest))
    return {"files": out[:20], "records": 0, "notes": "%d parquet shards" % len(out)}
