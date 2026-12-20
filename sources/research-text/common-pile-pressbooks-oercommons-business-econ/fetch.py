"""Fetch common-pile-pressbooks-oercommons-business-econ.

Common Pile v0.1 (EleutherAI / Toronto / Vector / HF) releases two open-educational-resource collections as gzip JSON
lines on Hugging Face, each document carrying its Creative Commons licence in metadata.license:
  common-pile/pressbooks   00000_pressbooks.json.gz (247 MB), 00001_pressbooks.json.gz (174 MB)  - Pressbooks books, one row per chapter
  common-pile/oercommons   00000_oercommons.json.gz (31 MB)                                      - OER Commons items
Only the finance, economics, accounting, business, commercial-law and tax share is wanted, so the fetcher keeps the rows
whose book title or subject matches FIN (see below) and writes them as JSON lines. Keyless; no account is needed for these
public files (Hugging Face may rate-limit anonymous clients; the http helper retries).

fetch(out_dir, limit=None)
  limit=N    -> sample: first 25 MB of the first Pressbooks shard (gzip prefix, stream-decoded) and first 6 MB of the
                OER Commons shard; keeps matching rows, keeps at most N rows per shard
  limit=None -> downloads all three shards in full (resumable), filters each to out_dir/finance-<shard>.jsonl
"""

import json
import re
import zlib
from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/common-pile/%s/resolve/main/%s"
SHARDS = [
    ("pressbooks", "00000_pressbooks.json.gz"),
    ("pressbooks", "00001_pressbooks.json.gz"),
    ("oercommons", "00000_oercommons.json.gz"),
]
SAMPLE_BYTES = {"pressbooks": 25_000_000, "oercommons": 6_000_000}

# Subject or title of the book/item. "management" alone and "labour" are left out on purpose: they pulled in
# nursing management, fisheries management and similar books when the share was measured.
FIN = re.compile(
    r"\b(financ\w*|accounting|accountan\w*|bookkeep\w*|econom\w*|banking|insurance|invest\w*|audit\w*|tax\b|taxation|"
    r"monetary|fiscal|payroll|securities|business|commerc\w*|entrepreneur\w*|marketing|real estate|human resource\w*|"
    r"contract law|company law|corporate law|commercial law)",
    re.I,
)


def keep(row):
    m = row.get("metadata") or {}
    return bool(FIN.search((m.get("subject") or "") + " | " + (m.get("title") or "")))


def _rows(chunks):
    """Stream-decode gzip chunks (an iterable of bytes; may end mid-stream) into JSON rows."""
    dec = zlib.decompressobj(31)
    tail = b""
    for raw in chunks:
        try:
            buf = tail + dec.decompress(raw)
        except zlib.error:
            return
        lines = buf.split(b"\n")
        tail = lines.pop()
        for line in lines:
            if line.strip():
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    if tail.strip():
        try:
            yield json.loads(tail)
        except ValueError:
            pass


def _file_chunks(path, size=1 << 22):
    with open(path, "rb") as fh:
        while True:
            b = fh.read(size)
            if not b:
                return
            yield b


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, kept, seen = [], 0, 0
    for ds, name in SHARDS:
        url = BASE % (ds, name)
        dest = out_dir / ("finance-" + name.replace(".json.gz", ".jsonl"))
        if limit is not None:
            chunks = [http.get(url, max_bytes=SAMPLE_BYTES[ds], timeout=180).content]
            if ds == "pressbooks" and name != SHARDS[0][1]:
                continue
        else:
            if dest.exists():
                files.append(str(dest))
                continue
            gz = out_dir / name
            if not gz.exists():
                http.download(url, gz, timeout=900)
            chunks = _file_chunks(gz)
        n = k = 0
        tmp = dest.with_suffix(".part")
        with open(tmp, "w", encoding="utf-8") as fh:
            for row in _rows(chunks):
                n += 1
                if keep(row):
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    k += 1
                    if limit is not None and k >= limit:
                        break
        tmp.replace(dest)
        files.append(str(dest))
        kept += k
        seen += n
    return {
        "files": files,
        "records": kept,
        "notes": "kept %d of %d rows read (finance/economics/business subject or title)" % (kept, seen),
    }
