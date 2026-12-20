"""Fetch wikidata-entity-dump: the complete Wikidata knowledge graph as one JSON dump.

https://dumps.wikimedia.org/wikidatawiki/entities/latest-all.json.bz2 is a single bz2 stream (about
104 GB) holding one JSON entity per line inside a JSON array: items (Q), properties (P) with labels
in ~300 languages, descriptions, aliases, all statements with qualifiers and references, sitelinks.
It is the open entity-linking backbone: companies, people (executives, politicians, owners), places,
financial instruments and the identifiers that join them (LEI, ISIN, CIK, ticker, OpenCorporates, ...).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N entities, decompressed from the first few MB read by HTTP Range
  limit=None -> the complete dump, saved as-is (resumable download of the .bz2)
"""

import bz2
from pathlib import Path

from ofd import http

DUMP = "https://dumps.wikimedia.org/wikidatawiki/entities/latest-all.json.bz2"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "latest-all.json.bz2"
        http.download(DUMP, dest)
        return {"files": [str(dest)], "records": None, "notes": "full dump; ~120M entities"}
    want = max(2_000_000, limit * 8000)  # ~100 KB uncompressed per early entity, ~10x compression
    raw = http.get(DUMP, max_bytes=want).content
    data = bz2.BZ2Decompressor().decompress(raw)
    lines = [ln.rstrip(b",") for ln in data.split(b"\n")[1:-1] if ln.startswith(b"{")][:limit]
    dest = out_dir / "latest-all.sample.jsonl"
    dest.write_bytes(b"\n".join(lines) + b"\n")
    return {"files": [str(dest)], "records": len(lines), "notes": "first %d entities of the dump" % len(lines)}
