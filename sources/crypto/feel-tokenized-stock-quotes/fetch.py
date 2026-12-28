"""Fetch the current tokenized stock quote snapshot from Feel.cash."""

import csv
import io
from pathlib import Path

from ofd import http

URL = "https://api.feel.cash/v1/stocks/quotes.csv"
REQUIRED = {
    "ticker", "issuer", "chain", "address", "side", "size_usd",
    "status", "price_per_share_usd", "quoted_at",
}


def fetch(out_dir, limit=None):
    """The snapshot is one small file. A sample and a full run both fetch it once."""
    response = http.get(URL, max_bytes=10_000_000)
    if response.truncated:
        raise ValueError("Quote snapshot exceeds the download limit")
    rows = csv.reader(io.StringIO(response.content.decode("utf-8-sig"), newline=""), strict=True)
    header = next(rows, [])
    if not REQUIRED.issubset(header):
        raise ValueError("Expected the tokenized stock quote CSV header")
    count = 0
    for row in rows:
        if len(row) != len(header):
            raise ValueError("Incomplete quote record at line %d" % rows.line_num)
        count += 1
    if not count:
        raise ValueError("Empty quote snapshot")
    path = Path(out_dir) / "quotes.csv"
    path.write_bytes(response.content)
    return {
        "files": [path.name],
        "records": count,
        "notes": "One snapshot including rows without a price. Check status and quoted_at per listing.",
    }
