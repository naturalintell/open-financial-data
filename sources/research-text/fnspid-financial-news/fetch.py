"""Fetch fnspid-financial-news: FNSPID, 15.7M time-aligned financial news records for ~4,775 S&P 500 companies 1999-2023.

Hugging Face dataset Zihan1004/FNSPID (CC BY-NC 4.0), keyless:
  https://huggingface.co/datasets/Zihan1004/FNSPID/resolve/main/Stock_news/nasdaq_exteral_data.csv
  https://huggingface.co/datasets/Zihan1004/FNSPID/resolve/main/Stock_news/All_external.csv
  https://huggingface.co/datasets/Zihan1004/FNSPID/resolve/main/Stock_price/full_history.zip   (prices, kept raw)
Columns include Date, Article_title, Stock_symbol, Url, Publisher, Author, Article, Lsa_summary, Luhn_summary, ...

fetch(out_dir, limit=None)
  limit=N    -> the first N MB (default 8) of each news CSV via Range requests.
  limit=None -> the complete files listed above, resumable.
"""

from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/Zihan1004/FNSPID/resolve/main/"
FILES = ["Stock_news/nasdaq_exteral_data.csv", "Stock_news/All_external.csv", "Stock_price/full_history.zip"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    got = []
    for name in FILES:
        if limit is not None and name.endswith(".zip"):
            continue
        dest = out_dir / Path(name).name
        if dest.exists():
            continue
        http.download(BASE + name, dest, max_bytes=(limit or 8) * 1_000_000 if limit is not None else None, timeout=900)
        got.append(str(dest))
    return {
        "files": got,
        "records": len(got),
        "notes": "sample = first %s MB of each news CSV" % (limit or 8) if limit is not None else "full files",
    }
