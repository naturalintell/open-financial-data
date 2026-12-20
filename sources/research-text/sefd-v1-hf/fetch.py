"""Fetch sefd-v1-hf: Stanford EDGAR Filings Dataset v1 (SEFD-v1) from Hugging Face.

Dataset anonymous-md/EDGAR_FILINGS_DATASET (CC BY-NC 4.0), the release linked from the project's GitHub README and from
arXiv 2606.18192. One Parquet shard per filing month, 2022-01 to 2025-06, zstd-compressed. Each row is one SEC filing
reconstructed into MultiMarkdown: accession, file_stem, year, month, parsed_md, char_count, md5, has_ocr, source_format.
Files are plain HTTPS downloads from the Hub (no token, no login). The file list and sizes come from the Hub API, nothing
is hard-coded.

fetch(out_dir, limit=None)
  limit=N    -> sample: README.md, datasheet.md, croissant.json and the publisher's own stratified sample
                sample/sfd-v1-sample.parquet (about 2 MB, 125 filings). N is unused beyond forcing sample mode.
  limit=None -> every file in the repo (about 41 GB, 42 monthly shards plus the sample and documents), resumable.
Parquet needs pyarrow or duckdb to read; this fetcher only downloads.
"""

from pathlib import Path

from ofd import http

REPO = "anonymous-md/EDGAR_FILINGS_DATASET"
HUB = "https://huggingface.co"
SAMPLE = ("README.md", "datasheet.md", "croissant.json", "sample/sfd-v1-sample.parquet")


def _files():
    info = http.get_json("%s/api/datasets/%s?blobs=true" % (HUB, REPO))
    return [(s["rfilename"], s.get("size") or 0) for s in info.get("siblings") or []]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _files()
    total = sum(size for _, size in files)
    shards = [name for name, _ in files if name.startswith("data/") and name.endswith(".parquet")]
    todo = [name for name, _ in files if name in SAMPLE] if limit is not None else [name for name, _ in files if not name.startswith(".")]
    got = []
    for name in todo:
        dest = out_dir / name
        if dest.exists() and dest.stat().st_size > 0:
            got.append(str(dest))
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        http.download("%s/datasets/%s/resolve/main/%s" % (HUB, REPO, name), dest, timeout=900)
        got.append(str(dest))
    return {
        "files": got,
        "records": len(got),
        "notes": "%d files in repo, %.1f GB, %d monthly Parquet shards" % (len(files), total / 1e9, len(shards)),
    }
