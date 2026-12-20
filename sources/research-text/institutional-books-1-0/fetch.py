"""Fetch institutional-books-1-0: Harvard Library "Institutional Books 1.0", ~983k public-domain volumes with OCR text.

Source: https://huggingface.co/datasets/institutional/institutional-books-1.0 (Parquet, 9,831 shards of ~96 MB, ~0.95 TB).
The dataset is gated ("auto" approval): a Hugging Face account must accept the terms once and send a read token.
fetch(out_dir, limit=None)
  limit=N    -> sample: README plus the first 12 MB of shard 0 via HTTP Range (a truncated Parquet file kept raw)
  limit=None -> every shard, resumable. Parquet needs pyarrow/polars/datasets to parse; this fetcher stores the raw files.
"""

from pathlib import Path

from ofd import config, http

REPO = "institutional/institutional-books-hl"  # renamed from institutional-books-1.0; the old id redirects
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/%s"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/data?recursive=false&limit=20000"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    token = config.require(
        "HF_TOKEN",
        "Create a free Hugging Face read token (https://huggingface.co/settings/tokens) and accept "
        "the terms at https://huggingface.co/datasets/" + REPO,
    )
    h = {"Authorization": "Bearer " + token}
    readme = out_dir / "README.md"
    http.download(RESOLVE % (REPO, "README.md"), str(readme), headers=h)
    if limit is not None:
        dest = out_dir / "train-00000-of-09831.partial.parquet"
        http.download(RESOLVE % (REPO, "data/train-00000-of-09831.parquet"), str(dest), headers=h, max_bytes=12_000_000)
        return {"files": [str(readme), str(dest)], "records": None, "notes": "truncated first shard (raw bytes)"}
    files = [str(readme)]
    for e in http.get_json(TREE % REPO, headers=h):
        if e["path"].endswith(".parquet"):
            dest = out_dir / e["path"]
            if not dest.exists():
                http.download(RESOLVE % (REPO, e["path"]), str(dest), headers=h, timeout=600)
            files.append(str(dest))
    return {"files": files, "records": None, "notes": "%d shards" % (len(files) - 1)}
