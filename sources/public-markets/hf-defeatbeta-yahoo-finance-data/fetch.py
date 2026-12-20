"""Fetch hf-defeatbeta-yahoo-finance-data: defeatbeta/yahoo-finance-data on Hugging Face (ODC-By).

Parquet tables compiled from Yahoo Finance, Nasdaq and U.S. Treasury public endpoints, refreshed regularly:
data/US/{stock_prices, stock_statement, stock_earning_call_transcripts, stock_news, stock_sec_filing, stock_profile,
stock_officers, stock_dividend_events, stock_split_events, stock_shares_outstanding, stock_revenue_breakdown,
stock_tailing_eps, stock_earning_calendar, daily_treasury_yield, exchange_rate}.parquet, data/HK/*, company_tickers.json,
spec.json (update log with file hashes). The dataset viewer is disabled, so files are saved raw (Parquet needs a
third-party reader).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README, spec.json, both company_tickers.json files (text) and the N smallest Parquet tables
                (raw bytes), plus the repo file listing
  limit=None -> every file in the repo (resumable); about 4.8 GB
"""

import json
from pathlib import Path

from ofd.kit import huggingface


DS = "defeatbeta/yahoo-finance-data"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = huggingface.list_files(DS)
    (out_dir / "tree.json").write_text(json.dumps([{"path": x["path"], "size": x["size"]} for x in tree], indent=1))
    files = [str(out_dir / "tree.json")]
    for p in ("README.md", "spec.json", "data/US/company_tickers.json"):
        files.append(huggingface.download_file(DS, p, out_dir / p))
    if limit is not None:
        parquet = sorted((x for x in tree if x["path"].endswith(".parquet")), key=lambda x: x["size"])
        for x in parquet[: max(1, limit)]:
            files.append(huggingface.download_file(DS, x["path"], out_dir / x["path"]))
        return {
            "files": files,
            "records": len(files),
            "notes": "%d files in repo, %.2f GB" % (len(tree), sum(x["size"] for x in tree) / 1e9),
        }
    for x in tree:
        files.append(huggingface.download_file(DS, x["path"], out_dir / x["path"]))
    return {"files": files, "records": len(files), "notes": "%d files" % len(files)}
