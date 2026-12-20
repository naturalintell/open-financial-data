"""Fetch hf-financial-sentiment-sets: Open financial sentiment datasets on Hugging Face.

Hugging Face dataset repos covered (REPOS below). Per repo the fetcher saves:
  card.json   Hub repo metadata (licence tag, downloads, tags, file list, card summary)
  size.json   datasets-server /size (row count and bytes per config and split)
  rows.jsonl  real records from datasets-server /rows (sample), one JSON object per row
  files.json  the repo file tree (path, size) from /api/datasets/<id>/tree/main?recursive=true
Full run (limit=None) additionally downloads every data file in the repo (parquet, jsonl, json, csv, tsv, txt, gz, zip),
via https://huggingface.co/datasets/<id>/resolve/main/<path>, skipping files that already exist (resumable).

fetch(out_dir, limit=None)
  limit=N    -> N rows per repo (datasets-server pages of <=100), same requests as the full run minus the shard downloads
  limit=None -> all metadata, 100-row page sample per config/split, plus every raw data file in the repo
"""

from ofd.kit import huggingface

REPOS = [
    "zeroshot/twitter-financial-news-sentiment",
    "Jean-Baptiste/financial_news_sentiment",
    "TimKoornstra/financial-tweets-sentiment",
    "NOSIBLE/financial-sentiment",
    "FinanceInc/auditor_sentiment",
    "nickmuchi/financial-classification",
    "ChanceFocus/flare-fiqasa",
]


def fetch(out_dir, limit=None):
    return huggingface.fetch_repos(out_dir, REPOS, limit)
