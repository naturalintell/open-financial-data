"""Fetch dolma35-s2orcforolmo-econ-business-law: academic full text (olmOCR-2) from the Dolma 3.5 pool, fields economics, business, law.

Source: https://huggingface.co/datasets/allenai/dolma3.5_pool (ODC-By, not gated, no token), folder
dolma4pdfs/s2orcforolmo_nogpl_ngram_filtered_license_partioned/__label__{economics,business,law}/qual_00NN/shard_XXXXXXXX_<licence>.jsonl.zst
(20 quality buckets per field; the licence suffix is cc0, cc_by, cc_by_sa, cc_by_nc, cc_by_nc_nd, ..., public domain or null = unknown).
One line = one PDF converted to Markdown-ish text by olmOCR-2: {"id", "text", "license", "fos" (field-of-study scores), "fos_max",
"attributes" (per-page language, table and diagram flags), "metadata": {"combined_quality_score", ...}}.

fetch(out_dir, limit=None)
  limit=N    -> sample: Range-read the first ~8 MB of the smallest-numbered cc_by shard of economics/qual_0010, decompress it with
                the system `zstd` binary (the standard library cannot read zstd) and keep the first N documents as sample.jsonl.
                Without `zstd` the raw slice is saved as sample.jsonl.zst.
  limit=None -> list the three field folders through the Hub tree API and download every shard (about 71 GB), resumable.
                Set DOLMA35_LABELS=economics,business to restrict the fields.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from ofd import http

REPO = "allenai/dolma3.5_pool"
BASE = "dolma4pdfs/s2orcforolmo_nogpl_ngram_filtered_license_partioned"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/" % REPO
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
LABELS = [x for x in os.environ.get("DOLMA35_LABELS", "economics,business,law").split(",") if x]


def tree(path):
    """One directory level of the Hub tree API (follows the Link-header paging at 1000 entries)."""
    out, url, params = [], TREE + path, {"limit": 1000}
    while url:
        r = http.get(url, params=params)
        out += r.json()
        m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("link", ""))
        url, params = (m.group(1) if m else None), None
    return out


def shards(label, buckets=None):
    """All (path, size) shard files of one field label, bucket by bucket."""
    res = []
    for b in tree("%s/__label__%s" % (BASE, label)):
        if b["type"] != "directory" or (buckets and b["path"].rsplit("/", 1)[-1] not in buckets):
            continue
        res += [(x["path"], x["size"]) for x in tree(b["path"]) if x["type"] == "file"]
    return sorted(res)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        files = [x for x in shards("economics", {"qual_0010"}) if x[0].endswith("_cc_by.jsonl.zst")]
        path = files[0][0]
        raw = http.get(RESOLVE + path, max_bytes=8_000_000).content
        if shutil.which("zstd"):
            p = subprocess.run(["zstd", "-dc"], input=raw, capture_output=True)  # truncated stream: keep what decoded
            good = []
            for ln in p.stdout.decode("utf-8", errors="replace").split("\n")[:-1]:
                try:
                    json.loads(ln)
                except ValueError:
                    break
                good.append(ln)
                if len(good) >= limit:
                    break
            dest = out_dir / "sample.jsonl"
            dest.write_text("\n".join(good) + "\n", encoding="utf-8")
            return {"files": [str(dest)], "records": len(good), "notes": "first %d docs of %s" % (len(good), path)}
        dest = out_dir / "sample.jsonl.zst"
        dest.write_bytes(raw)
        return {"files": [str(dest)], "records": 0, "notes": "zstd binary missing: raw slice of %s saved undecoded" % path}
    done = []
    for label in LABELS:
        for path, size in shards(label):
            dest = out_dir / label / path.split("/%s/" % ("__label__" + label), 1)[-1].replace("/", "__")
            if not (dest.exists() and dest.stat().st_size == size):
                http.download(RESOLVE + path, dest, timeout=900)
            done.append(str(dest))
    return {"files": done, "records": None, "notes": "%d shards downloaded" % len(done)}
