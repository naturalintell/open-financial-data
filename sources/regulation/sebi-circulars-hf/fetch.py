"""Fetch sebi-circulars-hf: SEBI circulars 2010-2026 as structured full text (opnsrcntrbtrian/sebi-circulars on Hugging Face).

Files used: corpus/corpus.jsonl (728 circulars, full text + metadata, 39 MB), lineage/lineage.jsonl (supersession edges),
README.md. The 327 MB chunks/ files are re-cuts of corpus.jsonl and are deliberately skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N x 400 KB of corpus.jsonl (Range request), plus README and lineage
  limit=None -> whole corpus.jsonl, lineage.jsonl, citation-normalization.jsonl, README.md (about 44 MB)
"""

from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/opnsrcntrbtrian/sebi-circulars/resolve/main/"
FILES = ["README.md", "corpus/corpus.jsonl", "lineage/lineage.jsonl", "citation-normalization/citation-normalization.jsonl"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files = []
    for rel in FILES:
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        cap = None
        if limit is not None:
            cap = limit * 400_000 if rel == "corpus/corpus.jsonl" else 300_000
        if not dest.exists():
            http.download(BASE + rel, dest, max_bytes=cap)
        files.append(str(dest))
    n = 0
    for line in (out_dir / "corpus/corpus.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.endswith("}"):
            n += 1
    return {
        "files": files,
        "records": n,
        "notes": "complete JSON lines in corpus.jsonl (sample is cut mid-record)" if limit is not None else "full corpus: 728 circulars",
    }
