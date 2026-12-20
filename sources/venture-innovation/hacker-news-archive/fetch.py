"""Fetch hacker-news-archive: every Hacker News item (stories, Ask/Show HN, comments, jobs, polls) since
2006 as monthly Parquet files, from the Hugging Face dataset open-index/hacker-news (ODC-By), which
mirrors the official keyless Firebase API (https://hacker-news.firebaseio.com/v0/).

Listing: https://huggingface.co/api/datasets/open-index/hacker-news/tree/main/data?recursive=true
Files:   https://huggingface.co/datasets/open-index/hacker-news/resolve/main/data/<YYYY>/<YYYY-MM>.parquet

Parquet is saved as-is (the standard library cannot read it; parse later with pyarrow or DuckDB).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N non-trivial monthly files (over 100 KB) in date order
  limit=None -> all ~240 monthly files (about 12.4 GB), resumable (existing files are skipped);
                the live 5-minute files under today/ are ignored because the next monthly file replaces them
"""

from pathlib import Path

from ofd import http

TREE = "https://huggingface.co/api/datasets/open-index/hacker-news/tree/main/data"
RESOLVE = "https://huggingface.co/datasets/open-index/hacker-news/resolve/main/"


def _monthly_files():
    entries = http.get_json(TREE, params={"recursive": "true"})
    files = [e for e in entries if e.get("type") == "file" and e["path"].endswith(".parquet")]
    return sorted(files, key=lambda e: e["path"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _monthly_files()
    if limit is not None:
        files = [e for e in files if e.get("size", 0) > 100_000][:limit]
    counts = {}
    for row in http.get_text(RESOLVE + "stats.csv").splitlines()[1:]:  # year,month,...,count,...
        c = row.split(",")
        if len(c) > 5:
            counts["%s-%02d" % (c[0], int(c[1]))] = int(c[4])
    out, total, items = [], 0, 0
    for e in files:
        items += counts.get(Path(e["path"]).stem, 0)
        dest = out_dir / Path(e["path"]).name
        if not dest.exists():
            http.download(RESOLVE + e["path"], dest, timeout=300)
        out.append(str(dest))
        total += e.get("size", 0)
    return {"files": out[:20], "records": items, "notes": "%d monthly parquet files, %.1f MB" % (len(out), total / 1e6)}
