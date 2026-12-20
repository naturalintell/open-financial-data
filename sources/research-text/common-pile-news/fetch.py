"""Fetch common-pile-news: Common Pile v0.1 "News" subset (CC BY / CC BY-SA news sites, plain text) from Hugging Face.

Files: https://huggingface.co/datasets/common-pile/news/resolve/main/v0/documents/<NNNNN>_<site>.jsonl.gz
Listing: https://huggingface.co/api/datasets/common-pile/news (siblings). Keyless.
Each JSONL record: id, text, source, added, created, metadata{license, url, ...}.

fetch(out_dir, limit=None)
  limit=N    -> download the first 8 MB of the first N shards (gzip is read progressively; a truncated file is
                valid up to the cut).
  limit=None -> every shard under v0/documents, resumable.
"""

from pathlib import Path

from ofd import http

REPO = "common-pile/news"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = http.get_json("https://huggingface.co/api/datasets/%s" % REPO)
    shards = [s["rfilename"] for s in info["siblings"] if s["rfilename"].endswith(".jsonl.gz")]
    if limit is not None:
        shards = shards[:limit]
    files = []
    for name in shards:
        dest = out_dir / Path(name).name
        if dest.exists():
            continue
        http.download(
            "https://huggingface.co/datasets/%s/resolve/main/%s" % (REPO, name),
            dest,
            max_bytes=8_000_000 if limit is not None else None,
            timeout=300,
        )
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "%d shards (sample = first 8 MB each, gzip text decompressed by the harness)" % len(files),
    }
