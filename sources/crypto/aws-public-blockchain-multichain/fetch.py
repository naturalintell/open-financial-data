"""Fetch aws-public-blockchain-multichain: the other chains in the AWS Public Blockchain Data bucket (v1.1).

s3://aws-public-blockchain/v1.1/ (anonymous HTTPS, no account) holds Parquet (and Stellar XDR) data for BNB Chain,
Cronos, Hyperliquid, Lighter, TON, Stellar and, from SonarX, Aptos, Arbitrum, Base, Provenance and XRP Ledger.
Bitcoin and Ethereum (v1.0) are separate sources. For each chain the tables are found with a delimiter listing,
then every object is listed (ListObjectsV2, 1000 per page) and downloaded unchanged.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N objects of every table of every chain, skipping objects over 1 MB among each table's first 3,000 keys
  limit=None -> every object of every table of every chain (resumable: complete files skipped).
                Tens of TB; set OFD_MULTICHAIN_ONLY=bnb,ton (comma list of chain prefixes after v1.1/) to narrow.
"""

import json
import re
import urllib.parse
from pathlib import Path

from ofd import config, http

BASE = "https://aws-public-blockchain.s3.us-east-2.amazonaws.com/"
CHAINS = [
    "bnb",
    "cronos",
    "hyperliquid",
    "lighter/core",
    "lighter/robinhood",
    "sonarx/aptos",
    "sonarx/arbitrum",
    "sonarx/base",
    "sonarx/provenance",
    "sonarx/xrp",
    "stellar",
    "ton",
]
SAMPLE_MAX_OBJECT = 1_000_000
_KEY = re.compile(r"<Contents><Key>(.*?)</Key>.*?<Size>(\d+)</Size>", re.S)
_PRE = re.compile(r"<CommonPrefixes><Prefix>(.*?)</Prefix>")


def _list(prefix, delimiter=None, max_objects=None, max_size=None, max_pages=None):
    """Return (objects, common_prefixes); objects filtered by size and capped at max_objects."""
    token, objs, prefixes, pages = None, [], [], 0
    while True:
        pages += 1
        params = {"list-type": "2", "prefix": prefix, "max-keys": 1000}
        if delimiter:
            params["delimiter"] = delimiter
        if token:
            params["continuation-token"] = token
        xml = http.get_text(BASE, params=params)
        prefixes += _PRE.findall(xml)
        for key, size in _KEY.findall(xml):
            size = int(size)
            if key.endswith("/") or (max_size is not None and size > max_size):
                continue
            objs.append((key, size))
            if max_objects and len(objs) >= max_objects:
                return objs, prefixes
        m = re.search(r"<NextContinuationToken>(.*?)</NextContinuationToken>", xml)
        if "<IsTruncated>true</IsTruncated>" not in xml or not m or (max_pages and pages >= max_pages):
            return objs, prefixes
        token = m.group(1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    only = [c.strip() for c in (config.get("OFD_MULTICHAIN_ONLY") or "").split(",") if c.strip()]
    files, n, total, manifest = [], 0, 0, []
    for chain in CHAINS:
        if only and not any(chain.startswith(o) for o in only):
            continue
        cp = "v1.1/%s/" % chain
        _, tables = _list(cp, delimiter="/")
        tables = [t for t in tables if t != cp] or [cp]
        for table in tables:
            if limit is not None:
                objs, _ = _list(table, max_objects=limit, max_size=SAMPLE_MAX_OBJECT, max_pages=3)
            else:
                objs, _ = _list(table)
            for key, size in objs:
                dest = out_dir / key[len("v1.1/") :]
                if not (dest.exists() and dest.stat().st_size == size):
                    http.download(BASE + urllib.parse.quote(key), dest)
                files.append(str(dest))
                manifest.append({"key": key, "bytes": size})
                n += 1
                total += size
    with open(out_dir / "manifest.jsonl", "w", encoding="utf-8") as fh:
        for row in manifest:
            fh.write(json.dumps(row) + "\n")
    return {
        "files": files[:60] + [str(out_dir / "manifest.jsonl")],
        "records": n,
        "notes": "%d objects, %.1f MB (raw Parquet/XDR)" % (n, total / 1e6),
    }
