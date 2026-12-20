"""Fetch dolma3-olmocr-finance-business: the finance_and_business topic folder of the Dolma 3 pool (olmOCR science PDFs).

Source: https://huggingface.co/datasets/allenai/dolma3_pool (ODC-By, not gated, no token). Folder
data/olmocr_science_pdfs-finance_and_business/ holds 2,314 shards shard_XXXXXXXX.jsonl.zst (about 35 MB each, 81.4 GB in all).
One line = one PDF converted to text by olmOCR: {"id", "text", "source", "created", "added", "metadata": {"Source-Url", ...}}.

fetch(out_dir, limit=None)
  limit=N    -> sample: read the first ~6 MB of the first shard through an HTTP Range request, decompress it with the
                system `zstd` binary when present (the standard library cannot read zstd) and keep the first N documents
                as sample.jsonl. Without `zstd` the raw 6 MB slice is saved as sample.jsonl.zst instead.
  limit=None -> list the folder through the Hub tree API and download every shard (resumable; finished files are skipped).
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

from ofd import http

REPO = "allenai/dolma3_pool"
FOLDER = "data/olmocr_science_pdfs-finance_and_business"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/%s" % (REPO, FOLDER)
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def list_shards(first_page_only=False):
    """All shard paths with sizes. The Hub pages the listing at 1000 entries and gives the next page in a Link header."""
    shards, url, params = [], TREE, {"limit": 1000}
    while url:
        r = http.get(url, params=params)
        shards += [(x["path"], x["size"]) for x in r.json() if x["type"] == "file" and x["path"].endswith(".jsonl.zst")]
        m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("link", ""))
        url, params = (m.group(1) if m else None), None
        if first_page_only:
            break
    return sorted(shards)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        shards = list_shards(first_page_only=True)
        path = shards[0][0]
        raw = http.get(RESOLVE + path, max_bytes=6_000_000).content
        if shutil.which("zstd"):
            p = subprocess.run(["zstd", "-dc"], input=raw, capture_output=True)  # truncated stream: keep what decoded
            lines = [ln for ln in p.stdout.decode("utf-8", errors="replace").split("\n")[:-1] if ln.startswith("{")][:limit]
            good = []
            for ln in lines:
                try:
                    json.loads(ln)
                    good.append(ln)
                except ValueError:
                    break
            dest = out_dir / "sample.jsonl"
            dest.write_text("\n".join(good) + "\n", encoding="utf-8")
            return {
                "files": [str(dest)],
                "records": len(good),
                "notes": "first %d docs of %s (%d shards listed on page 1)" % (len(good), path, len(shards)),
            }
        dest = out_dir / "sample.jsonl.zst"
        dest.write_bytes(raw)
        return {"files": [str(dest)], "records": 0, "notes": "zstd binary missing: raw 6 MB slice of %s saved undecoded" % path}
    files = []
    for path, size in list_shards():
        dest = out_dir / path.rsplit("/", 1)[-1]
        if not (dest.exists() and dest.stat().st_size == size):
            http.download(RESOLVE + path, dest, timeout=600)
        files.append(str(dest))
    return {"files": files, "records": None, "notes": "%d shards downloaded" % len(files)}
