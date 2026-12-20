"""Fetch patents-jpo-japan-fulltext-llmjp: Japanese patent full text (abstract, claims, description) extracted from
the Japan Patent Office's published data files by the LLM-jp Corpus Building WG (NII), sub-corpus `ja_patent` of
LLM-jp Corpus v4 (CC BY 4.0). The keyless Hugging Face mirror Podtech/llm-jp-corpus-v4-ja_patent holds the 621
jsonl.gz shards (58.2 GB gzip, one JSON per patent: {"text": ..., "meta": {...}}).

Listing: https://huggingface.co/api/datasets/Podtech/llm-jp-corpus-v4-ja_patent/tree/main
Files:   https://huggingface.co/datasets/Podtech/llm-jp-corpus-v4-ja_patent/resolve/main/NNNN.jsonl.gz
Upstream: https://gitlab.llm-jp.nii.ac.jp/datasets/llm-jp-corpus-v4 (ja/ja_patent)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first ~6 MB of shard 0000 streamed through gunzip; the first N complete
                patents are written to sample.jsonl
  limit=None -> all 621 shards saved as-is (about 58 GB), resumable (existing files skipped)
"""

import json
import zlib
from pathlib import Path

from ofd import http

REPO = "Podtech/llm-jp-corpus-v4-ja_patent"
TREE = "https://huggingface.co/api/datasets/%s/tree/main" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def _shards():
    try:
        e = http.get_json(TREE)
        names = sorted(x["path"] for x in e if x.get("type") == "file" and x["path"].endswith(".jsonl.gz"))
        if names:
            return names
    except http.FetchError:
        pass
    return ["%04d.jsonl.gz" % i for i in range(621)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = _shards()
    if limit is not None:
        raw = http.get(RESOLVE + names[0], max_bytes=6_000_000).content
        text = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
        lines = text.split(b"\n")[:-1]  # last line is cut by the byte limit
        dest = out_dir / "sample.jsonl"
        n = 0
        with open(dest, "w", encoding="utf-8") as fh:
            for ln in lines[:limit]:
                obj = json.loads(ln.decode("utf-8"))
                fh.write(json.dumps(obj, ensure_ascii=False) + "\n")
                n += 1
        return {"files": [str(dest)], "records": n, "notes": "head of %s (%d shards listed)" % (names[0], len(names))}
    out = []
    for nme in names:
        dest = out_dir / nme
        if not dest.exists():
            http.download(RESOLVE + nme, dest, timeout=600)
        out.append(str(dest))
    return {"files": out[:20], "records": 0, "notes": "%d shards" % len(out)}
