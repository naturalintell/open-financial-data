"""Fetch allenai-c4-realnewslike: the C4 'realnewslike' variant (news-domain pages from Common Crawl 2019-04), JSON lines.

Listing: https://huggingface.co/api/datasets/allenai/c4/tree/main/realnewslike (513 files, keyless)
Files:   https://huggingface.co/datasets/allenai/c4/resolve/main/realnewslike/c4-train.NNNNN-of-00512.json.gz
Record:  {"text": ..., "timestamp": ..., "url": ...}

fetch(out_dir, limit=None)
  limit=N    -> first 6 MB of N train shards spread evenly over the 512 (a gzip prefix is valid JSONL up to the cut);
                the harness decompresses and counts tokens.
  limit=None -> every train and validation shard, resumable (existing files are skipped).
The corpus is general news: filter to finance with a keyword or classifier pass downstream (about 7% of words).
"""

from pathlib import Path

from ofd import http

REPO = "allenai/c4"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/realnewslike" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = http.get_json(TREE)
    names = sorted(t["path"] for t in tree if t["path"].endswith(".json.gz"))
    train = [n for n in names if "c4-train" in n]
    if limit is not None:
        step = max(1, len(train) // limit)
        names = train[::step][:limit]
    files = []
    for name in names:
        dest = out_dir / Path(name).name
        if dest.exists():
            files.append(str(dest))
            continue
        http.download(RESOLVE + name, dest, max_bytes=6_000_000 if limit is not None else None, timeout=600)
        files.append(str(dest))
    return {
        "files": files,
        "records": len(files),
        "notes": "%d shard(s) of %d listed (sample = first 6 MB of each)" % (len(files), len(tree)),
    }
