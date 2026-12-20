"""Fetch ethereum-blockchain: the full Ethereum chain as daily Parquet tables from the AWS Public Blockchain Data bucket.

Source: s3://aws-public-blockchain/v1.0/eth/ (anonymous HTTPS, no account), tables:
  blocks, transactions, logs (event logs), token_transfers (ERC-20/721/1155 transfers),
  traces (internal calls) and contracts (deployed contract code), each as
  <table>/date=YYYY-MM-DD/*.parquet

The bucket is listed with the S3 REST ListObjectsV2 call over plain HTTPS, then each object is
downloaded as-is (Parquet is saved raw: no stdlib parser; decode later with pyarrow/duckdb).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N oldest daily partitions (files) of each table
  limit=None -> every file of every table, oldest first (resumable: complete files are skipped)
             about 7.9 TB, 24,600 files. A listing manifest is always written to manifest.jsonl.
"""

import json
import re
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://aws-public-blockchain.s3.us-east-2.amazonaws.com/"
PREFIX = "v1.0/eth/"
TABLES = ["blocks", "transactions", "logs", "token_transfers", "traces", "contracts"]
_KEY = re.compile(r"<Contents><Key>(.*?)</Key>.*?<Size>(\d+)</Size>", re.S)


def list_objects(prefix, max_objects=None):
    """Yield (key, size) for every object under prefix (ListObjectsV2, 1000 per page)."""
    token, seen = None, 0
    while True:
        params = {"list-type": "2", "prefix": prefix, "max-keys": 1000 if not max_objects else min(1000, max_objects - seen)}
        if token:
            params["continuation-token"] = token
        xml = http.get_text(BASE, params=params)
        for key, size in _KEY.findall(xml):
            if key.endswith("/"):
                continue
            yield key, int(size)
            seen += 1
            if max_objects and seen >= max_objects:
                return
        m = re.search(r"<NextContinuationToken>(.*?)</NextContinuationToken>", xml)
        if "<IsTruncated>true</IsTruncated>" not in xml or not m:
            return
        token = m.group(1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total_bytes, n = [], 0, 0
    manifest = []
    for table in TABLES:
        for key, size in list_objects(PREFIX + table + "/", max_objects=limit):
            manifest.append({"key": key, "bytes": size})
            dest = out_dir / key[len(PREFIX) :]
            if not (dest.exists() and dest.stat().st_size == size):
                http.download(BASE + urllib.parse.quote(key), dest)
            files.append(str(dest))
            total_bytes += size
            n += 1
    with open(out_dir / "manifest.jsonl", "w", encoding="utf-8") as fh:
        for row in manifest:
            fh.write(json.dumps(row) + "\n")
    return {
        "files": files + [str(out_dir / "manifest.jsonl")],
        "records": n,
        "notes": "%d parquet files, %.1f MB (raw Parquet, snappy)" % (n, total_bytes / 1e6),
    }
