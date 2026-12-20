"""Fetch common-pile-youtube-finance-economics.

Construction (asr, already done upstream): Common Pile v0.1 "youtube" collects 1.13 million videos (470,000 hours) from
about 2,000 hand-curated YouTube channels that publish under a CC BY licence, and transcribes each with OpenAI Whisper.
The result is 25 gzip JSON-lines shards on Hugging Face (common-pile/youtube, 8.0 GB gzip, 21.5 GB text), one row per
video: id, title, description, tags, channel_id, published_time, duration, text (the transcript), metadata.license.
The shards are shuffled across channels, so each shard is a fair sample of the whole.

This fetcher keeps only the videos whose title or tags carry finance, economics, investing, banking, tax, insurance,
accounting, crypto or monetary-policy vocabulary (STRICT below) and writes them as JSON lines.

fetch(out_dir, limit=None)
  limit=N    -> sample: first 30 MB of shard 00000 (gzip prefix, stream-decoded); keeps at most N matching videos
  limit=None -> all 25 shards (about 7.8 GB gzip), resumable, each filtered to out_dir/finance-<shard>.jsonl
"""

import json
import re
import zlib
from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/common-pile/youtube/resolve/main/%05d_youtube_commons.jsonl.gz"
N_SHARDS = 25  # 00000 .. 00024 (verified against the Hugging Face file listing; 00025+ return 404)
SAMPLE_BYTES = 30_000_000

STRICT = re.compile(
    r"\b(financ\w*|econom\w*|invest\w*|stocks?|stock market|banking|accounting|bookkeeping|taxes|taxation|insurance|"
    r"mortgage|inflation|interest rates?|federal reserve|central bank|monetary|fiscal|forex|bitcoin|crypto\w*|"
    r"retirement|portfolio|hedge fund|private equity|venture capital|capitalism|recession|gdp|bonds?|dividends?|"
    r"derivatives|audit\w*|securities)\b",
    re.I,
)


def _label(row):
    tags = row.get("tags")
    tags = " ".join(tags) if isinstance(tags, list) else str(tags or "")
    return (row.get("title") or "") + " " + tags


def keep(row):
    return bool(STRICT.search(_label(row)))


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
    shards = [0] if limit is not None else range(N_SHARDS)
    for i in shards:
        url = BASE % i
        dest = out_dir / ("finance-%05d.jsonl" % i)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        if limit is not None:
            chunks = [http.get(url, max_bytes=SAMPLE_BYTES, timeout=240).content]
        else:
            gz = out_dir / ("%05d_youtube_commons.jsonl.gz" % i)
            if not gz.exists():
                http.download(url, gz, timeout=1200)
            chunks = _file_chunks(gz)
        k = 0
        tmp = dest.with_suffix(".part")
        with open(tmp, "w", encoding="utf-8") as fh:
            for row in _rows(chunks):
                seen += 1
                if keep(row):
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    k += 1
                    if limit is not None and k >= limit:
                        break
        tmp.replace(dest)
        files.append(str(dest))
        kept += k
    return {
        "files": files,
        "records": kept,
        "notes": "kept %d of %d videos read (finance/economics vocabulary in title or tags)" % (kept, seen),
    }
