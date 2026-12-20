"""Fetch hf-neigezhu-china-a-share-1min: neigezhu/china-a-share-1min-ohlcv on Hugging Face.

3.48 billion one-minute OHLCV bars for 5,795 China A-share equities (SH, SZ, BJ), 2010-2026, as one Parquet file per
instrument under data/stock_1m/<EXCH>/<symbol>.parquet (43 GB), plus coverage and calendar tables under viewer/.
Parquet needs a third-party reader, so full-run files are saved raw.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README, the coverage and calendar tables, N x 100 rows of bars through the datasets-server
                /rows API written as CSV (spread over the dataset), and one small raw Parquet file
  limit=None -> every Parquet file under data/ and viewer/ (resumable); about 43 GB, 5,800 files
"""

from pathlib import Path

from ofd.kit import huggingface


DS = "neigezhu/china-a-share-1min-ohlcv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = huggingface.list_files(DS)
    files = [huggingface.download_file(DS, "README.md", out_dir / "README.md")]
    if limit is not None:
        pages = max(1, limit)
        n = huggingface.rows_to_csv(DS, "bars_sample", "train", out_dir / "bars_sample.csv", [i * 3000 for i in range(pages)], ndigits=4)
        files.append(str(out_dir / "bars_sample.csv"))
        for p in ("viewer/market_calendar.parquet", "viewer/instrument_coverage.parquet"):
            files.append(huggingface.download_file(DS, p, out_dir / p))
        small = sorted((x for x in tree if x["path"].startswith("data/stock_1m/") and x["size"] > 100_000), key=lambda x: x["size"])[0]
        files.append(huggingface.download_file(DS, small["path"], out_dir / small["path"]))
        return {
            "files": files,
            "records": n,
            "notes": "%d bars via datasets-server; %d files, %.1f GB in the repo" % (n, len(tree), sum(x["size"] for x in tree) / 1e9),
        }
    for x in tree:
        if x["path"].endswith(".parquet"):
            files.append(huggingface.download_file(DS, x["path"], out_dir / x["path"]))
    return {"files": files[:200], "records": len(files), "notes": "%d parquet files" % len(files)}
