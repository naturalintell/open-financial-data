"""Sampling and downloading the compressed JSON-lines shards of web-scale text corpora.

    from ofd.kit import shards

Corpora such as C4, DCLM, Dolma, HPLT, Nemotron-CC and RedPajama publish thousands of ``.jsonl.zst`` or
``.json.gz`` shards of hundreds of megabytes. A sample takes the first ``PREFIX_BYTES`` of a few shards spread
across the listing and decodes the truncated prefix to whole JSON lines; a full run downloads every shard
and writes a manifest.

The decoding and the choice of shards are pure functions (unit-tested); ``sample_shards`` and
``download_shards`` fetch through ``ofd.http``. Nothing runs at import time.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import http

PREFIX_BYTES = 2 * 1024 * 1024


def spread(items: Sequence[Any], n: int) -> List[Any]:
    """``n`` items taken from the middle of ``n`` equal slices of ``items`` (all of them when ``n`` covers the list)."""
    if n >= len(items):
        return list(items)
    step = len(items) / float(n)
    return [items[int(i * step + step / 2)] for i in range(n)]


def decode_prefix(raw: bytes, kind: str) -> Optional[bytes]:
    """Decode a truncated compressed prefix to whole JSON lines.

    ``kind`` is ``"zst"`` (needs the ``zstd`` command; returns None without it) or ``"gz"``. Everything after
    the last newline is dropped; a prefix that is not decodable gives ``b""``.
    """
    if kind == "zst":
        exe = shutil.which("zstd")
        if not exe:
            return None
        out = subprocess.run([exe, "-dc", "--no-check"], input=raw, capture_output=True).stdout
    else:
        try:
            out = zlib.decompressobj(31).decompress(raw)
        except zlib.error:
            out = b""
    cut = out.rfind(b"\n")
    return out[: cut + 1] if cut >= 0 else b""


def local_name(url: str) -> str:
    """A file name for a shard URL: the part after ``://`` with unsafe characters replaced, last 90 characters."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("://", 1)[1])[-90:]


def sample_shards(
    urls: Sequence[str], limit: int, kind: str, out_dir: Any, prefix_bytes: int = PREFIX_BYTES
) -> Tuple[List[str], int, List[str]]:
    """Sample ``limit`` shards spread across ``urls``: the first ``prefix_bytes`` of each, decoded to ``<name>.jsonl``.

    Without a decoder (``zstd`` missing) the raw prefix is kept as ``<name>.prefix`` and a note says so.
    Returns ``(files, documents, notes)``.
    """
    out_dir = Path(out_dir)
    files: List[str] = []
    docs = 0
    notes: List[str] = []
    for u in spread(urls, limit):
        raw = http.get(u, max_bytes=prefix_bytes, timeout=180).content
        name = local_name(u)
        dec = decode_prefix(raw, kind)
        if dec is None:
            dest = out_dir / (name + ".prefix")
            dest.write_bytes(raw)
            notes.append("no zstd binary: raw prefix kept for " + name)
        else:
            dest = out_dir / (name + ".jsonl")
            dest.write_bytes(dec)
            docs += dec.count(b"\n")
        files.append(str(dest))
    return files, docs, notes


def download_shards(urls: Sequence[str], out_dir: Any, manifest: List[Dict[str, Any]]) -> List[str]:
    """Download every shard to ``out_dir/<host>/<path>`` (existing files are skipped) and write ``manifest.json``.

    Returns the files downloaded in this run.
    """
    out_dir = Path(out_dir)
    files: List[str] = []
    for u in urls:
        dest = out_dir / u.split("://", 1)[1]
        if dest.exists():
            continue
        http.download(u, dest, timeout=600)
        files.append(str(dest))
    (out_dir / "manifest.json").write_text(json.dumps(manifest))
    return files
