"""Fetch thailand-legal-corpus-hf: phoneee/thai-legal-corpus v1 on Hugging Face (CC BY 4.0).

176,543 cleaned Thai legal documents, 6.0 GB of JSONL: 127,012 Supreme Court (Dika) rulings, 42,788 statutes from thailaw
and 6,743 statutes from the Council of State (krisdika), 1874-2026. The financial part is the civil and commercial
rulings (loans, mortgages, guarantees, cheques, tax, bankruptcy, insurance, hire-purchase).

fetch(out_dir, limit=None)
  limit=N    -> first N MB of data/train.jsonl (Range request; the last line is cut) plus corpus_stats.json and README.md
  limit=None -> data/train.jsonl, val.jsonl, test.jsonl (6.0 GB) and metadata/*.json[l] (72 MB), resumable
"""

from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/phoneee/thai-legal-corpus/resolve/main/"
SMALL = ["README.md", "corpus_stats.json"]
FULL = ["data/train.jsonl", "data/val.jsonl", "data/test.jsonl", "metadata/deka_citations.jsonl", "metadata/law_section_index.json"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files = []
    plan = [(p, None) for p in SMALL]
    plan += [("data/train.jsonl", max(1, limit) * 1_000_000)] if limit is not None else [(p, None) for p in FULL]
    for rel, cap in plan:
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            http.download(BASE + rel, dest, max_bytes=cap, timeout=900)
        files.append(str(dest))
    n = 0
    p = out_dir / "data/train.jsonl"
    if limit is not None and p.exists():
        n = sum(1 for line in p.read_text(encoding="utf-8", errors="ignore").splitlines()[:-1] if line.startswith("{"))
    return {
        "files": files,
        "records": n or len(files),
        "notes": "6.03 GB, 176,543 records in the full run" if limit is None else "truncated train.jsonl sample",
    }
