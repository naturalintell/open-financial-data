"""Fetch hf-polymarket-orderbook-archive: Joseph3222/polymarket-orderbook on Hugging Face (CC BY 4.0).

Normalised copy of the pmxt Polymarket CLOB archive: every WebSocket order-book event (book, price_change,
last_trade_price, tick_size_change) 2026-02-22 .. 2026-08-10 (config orderbook, 1.18 TB, 217.6 billion rows) and a
1-minute full-depth L2 roll-up (config orderbook_1min, 192 GB, 8.7 billion rows). One Parquet per UTC day.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README, N x 100 raw event rows (offsets spread across the first day) and N x 100
                1-minute snapshot rows through the datasets-server /rows API, written as CSV
  limit=None -> every daily Parquet file of both configs (resumable); about 1.37 TB. Set POLYMARKET_OB_CONFIGS=orderbook_1min
                to take only the roll-up (192 GB)
"""

import os
from pathlib import Path

from ofd.kit import huggingface


DS = "Joseph3222/polymarket-orderbook"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = [huggingface.download_file(DS, "README.md", out_dir / "README.md")]
    if limit is not None:
        pages = max(1, limit)
        n = huggingface.rows_to_csv(
            DS, "orderbook", "train", out_dir / "orderbook_events_sample.csv", [i * 5_000_000 for i in range(pages)], ndigits=6
        )
        n += huggingface.rows_to_csv(
            DS, "orderbook_1min", "train", out_dir / "orderbook_1min_sample.csv", [i * 5_000_000 for i in range(pages)], ndigits=6
        )
        files += [str(out_dir / "orderbook_events_sample.csv"), str(out_dir / "orderbook_1min_sample.csv")]
        return {"files": files, "records": n, "notes": "%d rows via datasets-server" % n}
    configs = os.environ.get("POLYMARKET_OB_CONFIGS", "orderbook,orderbook_1min").split(",")
    for cfg in configs:
        for x in huggingface.list_files(DS, cfg):
            files.append(huggingface.download_file(DS, x["path"], out_dir / x["path"]))
    return {"files": files[:200], "records": len(files), "notes": "%d parquet files" % len(files)}
