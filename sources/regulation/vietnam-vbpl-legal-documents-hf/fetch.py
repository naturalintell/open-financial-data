"""Fetch vietnam-vbpl-legal-documents-hf: th1nhng0/vietnamese-legal-documents on Hugging Face (CC BY 4.0).

The Vietnamese national legal-document portal vbpl.vn (Ministry of Justice): 171,556 laws, decrees, circulars, decisions and
provincial resolutions with metadata (title, number, type, sector 'nganh', field 'linh_vuc', issuing body, validity), 170,824 raw HTML bodies
(5.6 GB uncompressed) and 1.03 million amendment/citation relationships. Parquet (zstd) is saved raw; parsing is a later stage.
The 'legacy/' files (an older 518k-document crawl whose source is not documented on the card; sibling datasets from the
same lineage were pulled after a content-removal request by thuvienphapluat.vn) are NOT fetched.

fetch(out_dir, limit=None)
  limit=N    -> README.md, data/metadata.parquet (15 MB, whole), and the first N MB of data/content.parquet (Range; a truncated parquet is not readable by pyarrow, but its first zstd page decodes)
  limit=None -> data/metadata.parquet, data/relationships.parquet, data/content.parquet (about 0.81 GB), README.md, CHANGELOG.md
"""

from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/th1nhng0/vietnamese-legal-documents/resolve/main/"
FILES = ["README.md", "CHANGELOG.md", "data/metadata.parquet", "data/relationships.parquet", "data/content.parquet"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files = []
    for rel in FILES:
        if limit is not None and rel in ("CHANGELOG.md", "data/relationships.parquet"):
            continue
        cap = max(1, limit) * 1_000_000 if (limit is not None and rel == "data/content.parquet") else None
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            http.download(BASE + rel, dest, max_bytes=cap, timeout=900)
        files.append(str(dest))
    return {
        "files": files,
        "records": 171556,
        "notes": "metadata rows in the full dataset; content.parquet is truncated in sample mode"
        if limit is not None
        else "all of data/ (0.81 GB)",
    }
