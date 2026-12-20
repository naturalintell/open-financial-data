"""Fetch hf-rissin-nse-options-intraday: rissin/nse-options-intraday on Hugging Face.

NSE index options (NIFTY, BANKNIFTY, SENSEX): daily EOD bhavcopy-derived rows 2001-present and 1-minute Upstox candles 2024-present, one canonical schema (about 259 million rows, 65 files, 2.5 GB).
Parquet needs a third-party reader, so the full run saves the raw files.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README plus N x 100 rows read through the datasets-server /rows API at evenly spaced offsets
                and written as CSV (the same rows a parquet reader would give)
  limit=None -> every Parquet file in the repo (resumable: existing files are skipped); 65 files, 2.5 GB
"""

from pathlib import Path

from ofd.kit import huggingface

DS = "rissin/nse-options-intraday"
CONFIG, SPLIT = "default", "train"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = [huggingface.download_file(DS, "README.md", out_dir / "README.md")]
    if limit is not None:
        pages = max(1, limit)
        n_total = huggingface.total_rows(DS)
        offsets = huggingface.evenly_spaced_offsets(n_total, pages)
        n = huggingface.rows_to_csv(DS, CONFIG, SPLIT, out_dir / "rows_sample.csv", offsets)
        files.append(str(out_dir / "rows_sample.csv"))
        return {"files": files, "records": n, "notes": "%d rows spread over %d offsets of %d total rows" % (n, pages, n_total)}
    tree = huggingface.list_files(DS)
    for x in tree:
        if x["path"].endswith(".parquet"):
            files.append(huggingface.download_file(DS, x["path"], out_dir / x["path"]))
    return {
        "files": files[:200],
        "records": len(files),
        "notes": "%d parquet files, %.1f GB" % (len(files) - 1, sum(x["size"] for x in tree) / 1e9),
    }
