"""Fetch hf-range3-edinet-annual-pdfs: Japanese annual securities reports (yuho) as PDFs.

Hugging Face dataset range3/edinet-annual (PDL 1.0, derived from EDINET): metadata.csv plus pdfs/<year>/<docID>.pdf,
3,942 reports filed during calendar 2024. Keyless static file tree.

fetch(out_dir, limit=None)
  limit=N    -> metadata.csv plus the first N PDFs (spread across the file so months differ)
  limit=None -> metadata.csv plus every PDF (about 3.2 GB), resumable (existing files are skipped)
"""

import csv
import io
from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/range3/edinet-annual/resolve/main/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = out_dir / "metadata.csv"
    http.download(BASE + "metadata.csv", meta)
    rows = list(csv.DictReader(io.StringIO(meta.read_text(encoding="utf-8"))))
    if limit is not None:
        step = max(1, len(rows) // max(1, limit))
        rows = rows[::step][:limit]
    files, n = [str(meta)], 0
    for r in rows:
        dest = out_dir / r["file_name"]
        if not dest.exists():
            http.download(BASE + r["file_name"], dest)
        files.append(str(dest))
        n += 1
    return {
        "files": files,
        "records": n,
        "notes": "PDF yuho; run pdftotext -layout to get text (about 110k non-space characters per report)",
    }
