"""Fetch dolma3-pool-finance-business-web: Dolma 3 pool, WebOrganizer topic "finance_and_business" (Common Crawl web pages, 18 quality vigintiles), allenai/dolma3_pool on Hugging Face.

Listing: https://huggingface.co/api/datasets/allenai/dolma3_pool/tree/main/data   (one directory per source-topic[-vigintile])
         https://huggingface.co/api/datasets/allenai/dolma3_pool/tree/main/data/<dir>?limit=1000  (paginated by Link: rel="next")
Files:   https://huggingface.co/datasets/allenai/dolma3_pool/resolve/main/data/<dir>/shard_NNNNNNNN.jsonl.zst
Record:  {"id", "text", "metadata": {cc_dump, warc_url, warc_date, lang, dolma2_qc, weborganizer{...topic scores}, ...}}
Directories used: data/common_crawl-finance_and_business-0002 .. -0019

fetch(out_dir, limit=None)
  limit=N    -> first 2 MB of the first shard of N directories (a truncated zstd stream decodes up to the cut); if the `zstd`
                binary is on PATH the prefix is also decoded to <name>.head.jsonl so the sample can be read and token-counted.
  limit=None -> every shard of every directory, resumable (existing files are skipped). Raw .zst is saved; the scraping
                session needs zstd (CLI or the `zstandard` package), which is outside the standard library.
"""

import re
import shutil
import subprocess
from pathlib import Path

from ofd import http

REPO = "allenai/dolma3_pool"
API = "https://huggingface.co/api/datasets/%s/tree/main/" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
PREFIX = "common_crawl-finance_and_business-"
EXACT = False


def _ls(path):
    url = API + path + "?limit=1000"
    out = []
    while url:
        r = http.get(url)
        out += r.json()
        m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("link", "") or r.headers.get("Link", ""))
        url = m.group(1) if m else None
    return out


def _dirs():
    names = [t["path"] for t in _ls("data") if t.get("type") == "directory"]
    return sorted(n for n in names if (n.split("/")[-1] == PREFIX if EXACT else n.split("/")[-1].startswith(PREFIX)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dirs = _dirs()
    if limit is not None:
        step = max(1, len(dirs) // limit)
        dirs = dirs[::step][:limit]
    files, n_shards = [], 0
    for d in dirs:
        shards = sorted(t["path"] for t in _ls(d) if t.get("type") == "file" and t["path"].endswith(".jsonl.zst"))
        if limit is not None:
            shards = shards[:1]
        for s in shards:
            dest = out_dir / (d.split("/")[-1] + "__" + Path(s).name)
            if not dest.exists():
                http.download(RESOLVE + s, dest, max_bytes=2_000_000 if limit is not None else None, timeout=3600)
            files.append(str(dest))
            n_shards += 1
            if limit is not None and shutil.which("zstd"):
                head = Path(str(dest) + ".head.jsonl")
                proc = subprocess.run(["zstd", "-dc", str(dest)], capture_output=True)  # nonzero exit on the truncated tail is expected
                lines = proc.stdout[:5_000_000].split(b"\n")[:-1]  # drop the cut last line
                head.write_bytes(b"\n".join(lines) + b"\n")
                files.append(str(head))
    return {
        "files": files,
        "records": n_shards,
        "notes": "%d shard(s) from %d director(ies) of %d matching; sample = first 2 MB of a shard"
        % (n_shards, len(dirs), len(_dirs()) if limit is not None else len(dirs)),
    }
