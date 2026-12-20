"""Fetch hf-dartlab-dart-event-disclosures: Korean DART event and ad-hoc disclosures, full document XML by filing day, as Parquet.

Hugging Face dataset repo eddmpython/dartlab-data, folder dart/allFilings/ (one Parquet per filing day, content_raw holds the filing XML).
Saves manifest.jsonl (every file path, size, blob oid from the Hub tree API; paged through the Link header)
and the Parquet files themselves. Parquet cannot be parsed with the standard library, so the raw files are
stored as they are; the later parsing stage needs pyarrow (columns noted in source.json).

fetch(out_dir, limit=None)
  limit=N    -> manifest of the whole folder, plus the N smallest-but-not-trivial files (at most ~3 MB each)
  limit=None -> manifest plus every file in the folder, skipping files that already exist (resumable)
"""

import json
import re
from pathlib import Path

from ofd import http

REPO = "eddmpython/dartlab-data"
PREFIX = "dart/allFilings"
API = "https://huggingface.co/api/datasets/%s/tree/main/%s" % (REPO, PREFIX)
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
DAY_FILE = re.compile(r"/\d{8}\.parquet$")  # one file per filing day; skips recent.parquet (duplicate rows)
SAMPLE_MIN, SAMPLE_MAX = 500000, 3000000  # bytes: sample picks files in this size band


def _next_link(link):
    for part in (link or "").split(","):
        if 'rel="next"' in part:
            return part[part.find("<") + 1 : part.find(">")]
    return None


def list_files():
    url, out = API + "?limit=1000", []
    while url:
        r = http.get(url)
        out += [e for e in r.json() if e.get("type") == "file" and DAY_FILE.search(e["path"])]
        url = _next_link(r.headers.get("link") or r.headers.get("Link"))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = list_files()
    man = out_dir / "manifest.jsonl"
    with open(man, "w", encoding="utf-8") as fh:
        for e in files:
            fh.write(json.dumps({"path": e["path"], "size": e.get("size"), "oid": e.get("oid")}) + "\n")
    chosen = files
    if limit is not None:
        chosen = [e for e in files if SAMPLE_MIN <= (e.get("size") or 0) <= SAMPLE_MAX][:limit]
    got = [str(man)]
    for e in chosen:
        dest = out_dir / e["path"]
        if dest.exists() and dest.stat().st_size == e.get("size"):
            got.append(str(dest))
            continue
        http.download(RESOLVE + e["path"], dest)
        got.append(str(dest))
    total = sum(e.get("size") or 0 for e in files)
    return {
        "files": got,
        "records": len(chosen),
        "notes": "%d files, %.2f GB listed in %s; downloaded %d" % (len(files), total / 1e9, PREFIX, len(chosen)),
    }
