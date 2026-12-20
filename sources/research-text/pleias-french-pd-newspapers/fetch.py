"""Fetch pleias-french-pd-newspapers: French public-domain newspapers and periodicals from Gallica (PleIAs).

Source: Hugging Face dataset repo(s) PleIAs/French-PD-Newspapers. Rows are full-text OCR documents stored as Parquet shards.
  files.jsonl     manifest of every shard (path, size, download URL) listed through the Hub tree API (keyless)
  rows_<n>.jsonl  sample rows read through the Hub dataset viewer API (datasets-server /first-rows), text capped at
                  60000 characters per row in sample mode only
  data/...        (full run only) the Parquet shards, downloaded from the Hub resolve URLs, resumable
fetch(out_dir, limit=None)
  limit=N    -> sample: the manifest plus the first N (at most 100) rows of each dataset via /first-rows
  limit=None -> the manifest plus every shard (about 287 GB). Parquet needs pyarrow later; this fetcher only stores raw files.
"""

import re

from ofd import http
from ofd.kit import huggingface

http.set_min_interval("huggingface.co", 1.0)
DATASETS = ["PleIAs/French-PD-Newspapers"]
SHARD_RE = re.compile("\\.parquet$")
TEXT_CAP = 60000


def fetch(out_dir, limit=None):
    return huggingface.fetch_shards(out_dir, DATASETS, SHARD_RE, TEXT_CAP, limit)
