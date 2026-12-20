"""Fetch australia-open-legal-corpus: Open Australian Legal Corpus (Isaacus), Hugging Face dataset.

One 9.4 GB JSON-lines file, corpus.jsonl; each line has version_id, type, jurisdiction, source, mime, date,
citation, url, when_scraped, text. Covers Commonwealth, NSW, Queensland, WA, SA, Tasmania and Norfolk Island
legislation plus Federal Court, High Court and NSW decisions (232,560 documents, v7.x snapshot of March 2025).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N complete lines, read from the head of the remote file with a Range request
  limit=None -> the whole corpus.jsonl (resumable download; existing partial file is continued)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://huggingface.co/datasets/isaacus/open-australian-legal-corpus/resolve/main/corpus.jsonl"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "corpus.jsonl"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": 0, "notes": "full corpus.jsonl (about 9.4 GB)"}
    size = 4_000_000
    while True:
        raw = http.get(URL, max_bytes=size).content
        lines = raw.split(b"\n")[:-1]
        if len(lines) >= limit or len(raw) < size or size >= 64_000_000:
            break
        size *= 3
    rows = [json.loads(l) for l in lines[:limit]]
    dest = out_dir / "corpus.sample.jsonl"
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"files": [str(dest)], "records": len(rows), "notes": "first %d documents (%.1f MB read)" % (len(rows), len(raw) / 1e6)}
