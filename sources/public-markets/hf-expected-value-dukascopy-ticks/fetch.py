"""Fetch hf-expected-value-dukascopy-ticks: expected-value/dukascopy-ticks on Hugging Face.

Tick-level bid/ask quotes with volumes for 9 FX pairs, 2003/2020-2026, converted from Dukascopy public historical data (about 2.08 billion rows, 906 files, 21.4 GB).
Parquet needs a third-party reader, so the full run saves the raw files.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README plus N x 100 rows read through the datasets-server /rows API at evenly spaced offsets
                and written as CSV (the same rows a parquet reader would give)
  limit=None -> every Parquet file in the repo (resumable: existing files are skipped); about 900 files, 21.4 GB
"""

from pathlib import Path

from ofd import http
from ofd.kit import huggingface

DS = "expected-value/dukascopy-ticks"
CONFIG, SPLIT = "default", "train"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = [huggingface.download_file(DS, "README.md", out_dir / "README.md")]
    if limit is not None:
        pages = max(1, limit)
        n_total = huggingface.total_rows(DS)
        offsets = huggingface.evenly_spaced_offsets(n_total, pages)
        try:
            n = huggingface.rows_to_csv(DS, CONFIG, SPLIT, out_dir / "rows_sample.csv", offsets)
        except http.FetchError:
            # the /rows API crashes on this repo at times; /first-rows still serves the first 100 rows
            r = http.get_json(huggingface.SERVER + "/first-rows", params={"dataset": DS, "config": CONFIG, "split": SPLIT})
            cols = [f["name"] for f in r["features"]]
            (out_dir / "rows_sample.csv").write_text(huggingface.rows_csv_text(cols, [x["row"] for x in r["rows"]]), encoding="utf-8")
            n = len(r["rows"])
        files.append(str(out_dir / "rows_sample.csv"))
        small = sorted((x for x in huggingface.list_files(DS) if x["path"].endswith(".parquet")), key=lambda x: x["size"])[0]
        files.append(huggingface.download_file(DS, small["path"], out_dir / small["path"]))
        return {
            "files": files,
            "records": n,
            "notes": "%d rows as CSV plus smallest parquet %s (%.1f MB); %d total rows" % (n, small["path"], small["size"] / 1e6, n_total),
        }
    tree = huggingface.list_files(DS)
    for x in tree:
        if x["path"].endswith(".parquet"):
            files.append(huggingface.download_file(DS, x["path"], out_dir / x["path"]))
    return {
        "files": files[:200],
        "records": len(files),
        "notes": "%d parquet files, %.1f GB" % (len(files) - 1, sum(x["size"] for x in tree) / 1e9),
    }
