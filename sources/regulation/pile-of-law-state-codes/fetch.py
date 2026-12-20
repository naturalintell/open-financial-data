"""Fetch pile-of-law-state-codes: statutes of every US state as compiled in the Pile of Law.

Source: Hugging Face dataset pile-of-law/pile-of-law, subset "state_code": one xz-compressed JSON-lines file
per split (train, validation). Each line is {"url", "text", "created_timestamp", "downloaded_timestamp"}.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N complete records of the train split, read from the head of the
                remote xz file with HTTP Range requests (the compressed file is never downloaded whole)
  limit=None -> both splits as the original .jsonl.xz files (resumable; existing files are skipped)
"""

import json
import lzma
from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/pile-of-law/pile-of-law/resolve/main/data/%s.state_code.jsonl.xz"
SPLITS = ["train", "validation"]


def _head_records(url, n, start_bytes=2_000_000, cap_bytes=60_000_000):
    """First n complete JSON lines of a remote .jsonl.xz, fetching a growing prefix with Range requests."""
    size = start_bytes
    while True:
        raw = http.get(url, max_bytes=size).content
        out = lzma.LZMADecompressor().decompress(raw)
        lines = out.split(b"\n")[:-1]  # last element is a possibly truncated line
        if len(lines) >= n or size >= cap_bytes or len(raw) < size:
            return [json.loads(l) for l in lines[:n]], len(raw)
        size *= 3


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        recs, nraw = _head_records(BASE % "train", limit)
        dest = out_dir / "train.sample.jsonl"
        with open(dest, "w", encoding="utf-8") as fh:
            for r in recs:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        return {
            "files": [str(dest)],
            "records": len(recs),
            "notes": "first %d records of the train split (read %.1f MB of compressed data)" % (len(recs), nraw / 1e6),
        }
    files = []
    for split in SPLITS:
        dest = out_dir / ("%s.state_code.jsonl.xz" % split)
        if not dest.exists():
            http.download(BASE % split, dest)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "downloaded %d xz files" % len(files)}
