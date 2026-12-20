"""Fetch sourcify-verified-contracts-export: Sourcify's public Parquet export of verified smart-contract source code.

Sourcify (Ethereum Foundation-backed) verifies deployed contracts against their source and publishes its whole
database as Parquet in a public bucket, https://export.sourcify.dev/ (listing via the S3-style ?list-type=2 API).
Tables fetched: v2/sources (source_hash, content: the deduplicated Solidity/Vyper/Yul source files),
v2/compiled_contracts_sources (maps each compilation to its source files and paths) and v2/signatures
(function/event/error signatures). The other tables (code, compiled_contracts, contract_deployments,
verified_contracts, ...) are bytecode and join tables and are listed in the manifest but not downloaded.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: stats.json, the full bucket listing, and the N smallest files (under 12 MB) of each table
  limit=None -> stats.json, the listing and every file of the tables above (about 21 GB; resumable)
"""

import json
import re
from pathlib import Path
from urllib.parse import quote

from ofd import http

BUCKET = "https://export.sourcify.dev/"
TABLES = ("sources", "compiled_contracts_sources", "signatures")


def list_bucket(prefix="v2/"):
    rows, token = [], None
    while True:
        url = BUCKET + "?list-type=2&prefix=" + quote(prefix) + ("&continuation-token=" + quote(token) if token else "")
        xml = http.get_text(url)
        rows += [(k, int(s)) for k, s in re.findall(r"<Key>([^<]*)</Key>.*?<Size>(\d+)</Size>", xml, flags=re.S)]
        m = re.search(r"<NextContinuationToken>([^<]*)</NextContinuationToken>", xml)
        if not m:
            return rows
        token = m.group(1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = list_bucket()
    (out_dir / "listing.jsonl").write_text("".join(json.dumps({"key": k, "bytes": s}) + "\n" for k, s in rows))
    http.download(BUCKET + "v2/stats.json", out_dir / "stats.json")
    files = [str(out_dir / "listing.jsonl"), str(out_dir / "stats.json")]
    total = 0
    for table in TABLES:
        sel = sorted((s, k) for k, s in rows if k.startswith("v2/%s/" % table))
        if limit is not None:
            sel = [x for x in sel if x[0] < 12_000_000][: max(1, limit)]  # keep samples small
        else:
            sel = sorted(sel, key=lambda x: x[1])
        for size, key in sel:
            dest = out_dir / key
            if not (dest.exists() and dest.stat().st_size == size):
                http.download(BUCKET + key, dest)
            files.append(str(dest))
            total += size
    return {
        "files": files,
        "records": len(files) - 2,
        "notes": "%d bucket objects listed; %d parquet files, %.1f MB downloaded" % (len(rows), len(files) - 2, total / 1e6),
    }
