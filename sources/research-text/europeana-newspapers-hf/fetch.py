"""Fetch europeana-newspapers-hf: Europeana Newspapers full-text OCR (BigLAM).

Source: Hugging Face dataset repo(s) biglam/europeana_newspapers. Rows are full-text OCR documents stored as Parquet shards.
  files.jsonl     manifest of every shard (path, size, download URL) listed through the Hub tree API (keyless)
  rows_<n>.jsonl  sample rows read through the Hub dataset viewer API (datasets-server /first-rows), text capped at
                  30000 characters per row in sample mode only
  data/...        (full run only) the Parquet shards, downloaded from the Hub resolve URLs, resumable
fetch(out_dir, limit=None)
  limit=N    -> sample: the manifest plus the first N (at most 100) rows of each dataset via /first-rows
  limit=None -> the manifest plus every shard (the data/ text shards, about 54 GB; the alto/ shards hold raw ALTO XML, about 423 GB, and are skipped). Parquet needs pyarrow later; this fetcher only stores raw files.
"""

import re

from ofd import http
from ofd.kit import huggingface

http.set_min_interval("huggingface.co", 1.0)
DATASETS = ["biglam/europeana_newspapers"]
SHARD_RE = re.compile("^data/.*\\.parquet$")
TEXT_CAP = 30000


def fetch(out_dir, limit=None):
    return huggingface.fetch_shards(out_dir, DATASETS, SHARD_RE, TEXT_CAP, limit)
