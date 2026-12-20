"""Fetch canada-a2aj-case-law: Canadian court and tribunal decisions (A2AJ), with English and French text and citation networks.

Source: Hugging Face dataset a2aj/canadian-case-law, one Parquet file per court or tribunal ("<CODE>/train.parquet"). Parquet needs a
third-party reader (pyarrow, pandas or duckdb), which the factory does not use, so the raw files are saved as is.
Each row is one decision with English and French text columns.
File list and sizes come from https://huggingface.co/api/datasets/a2aj/canadian-case-law?blobs=true .

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest Parquet files above 1 MB (a few MB each), downloaded whole
  limit=None -> every Parquet file (resumable: existing files are skipped; interrupted .part files resume)
"""

from pathlib import Path

from ofd import http

REPO = "a2aj/canadian-case-law"
API = "https://huggingface.co/api/datasets/" + REPO
FILE = "https://huggingface.co/datasets/" + REPO + "/resolve/main/%s"


def _parquet_files():
    info = http.get_json(API, params={"blobs": "true"})
    return sorted(
        ((s["rfilename"], s.get("size") or 0) for s in info["siblings"] if s["rfilename"].endswith(".parquet")), key=lambda x: x[1]
    )


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _parquet_files()
    if limit is not None:
        files = [f for f in files if f[1] > 1_000_000][:limit]
    paths, nbytes = [], 0
    for name, size in files:
        dest = out_dir / name
        if not dest.exists():
            http.download(FILE % name, dest)
        paths.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": paths[:20],
        "records": len(paths),
        "notes": "%d parquet files, %.1f MB (records are rows inside the files; count them with a Parquet reader)"
        % (len(paths), nbytes / 1e6),
    }
