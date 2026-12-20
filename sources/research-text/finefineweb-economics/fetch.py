"""Fetch finefineweb-economics: FineFineWeb "economics" domain (m-a-p/FineFineWeb on Hugging Face).

Listing: https://huggingface.co/api/datasets/m-a-p/FineFineWeb/tree/main/economics?limit=1000 (paginated by Link: rel="next")
Files:   https://huggingface.co/datasets/m-a-p/FineFineWeb/resolve/main/economics/economics_NNNNNN.jsonl  (about 400 MB each, plain JSONL)
Record:  {url, date, file_path, language_score, token_count, dump, global_id, lang, text, domain, round}
The shards are shuffled across Common Crawl dumps, so a prefix of any shard is a random sample.

fetch(out_dir, limit=None)
  limit=N    -> first 1.5 MB of N shards spread evenly over the listing (a prefix of a JSONL file is valid up to the last newline)
  limit=None -> every shard of the domain (2734 files, about 1116 GB), resumable (existing files are skipped)
"""

from pathlib import Path

from ofd import http
from ofd.kit import huggingface

DOMAIN = "economics"
REPO = "m-a-p/FineFineWeb"
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO


def _list_files():
    url = "https://huggingface.co/api/datasets/%s/tree/main/%s?limit=1000" % (REPO, DOMAIN)
    return sorted(t["path"] for t in huggingface.list_paged(url) if t.get("type") == "file" and t["path"].endswith(".jsonl"))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = _list_files()
    total = len(names)
    if limit is not None:
        step = max(1, total // limit)
        names = names[::step][:limit]
    files = []
    for name in names:
        dest = out_dir / Path(name).name
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        http.download(RESOLVE + name, dest, max_bytes=1_500_000 if limit is not None else None, timeout=3600)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d of %d listed shards (sample = first 1.5 MB of each)" % (len(files), total)}
