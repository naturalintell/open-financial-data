"""Fetch gleif-isin-lei-mapping: GLEIF's daily ISIN -> LEI relationship file.

The file is published by ANNA/GLEIF: one row per ISIN with the LEI of the issuer. The mapping
API (mapping.gleif.org) lists the published files, newest first; each has a download link.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: only the first ~N rows of the CSV. The server does not support HTTP
                Range, so we stream the first few hundred KB of the zip and inflate that prefix
                with zlib, then close the connection.
  limit=None -> the latest complete zip, saved as-is (resumable)
"""

import json
import struct
import zlib
from pathlib import Path

from ofd import http

LATEST = "https://mapping.gleif.org/api/v2/isin-lei/latest"


def _first_member_prefix(zip_prefix):
    """Inflate the first member of a (possibly truncated) zip held in memory."""
    if zip_prefix[:4] != b"PK\x03\x04":
        raise http.FetchError("response is not a zip file")
    method = struct.unpack("<H", zip_prefix[8:10])[0]
    nlen, elen = struct.unpack("<HH", zip_prefix[26:30])
    body = zip_prefix[30 + nlen + elen :]
    name = zip_prefix[30 : 30 + nlen].decode("utf-8", "replace")
    if method == 0:
        return name, body
    d = zlib.decompressobj(-zlib.MAX_WBITS)
    return name, d.decompress(body)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_json(LATEST)["data"]
    attrs = meta["attributes"]
    (out_dir / "latest.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    url = attrs["downloadLink"]
    files = [str(out_dir / "latest.json")]
    if limit is None:
        dest = out_dir / attrs["fileName"]
        if not dest.exists():
            http.download(url, dest)
        files.append(str(dest))
        return {"files": files, "records": None, "notes": "full file %s" % attrs["fileName"]}
    want = max(4096, limit * 60)  # ~37 bytes per row uncompressed, ~4x compression: 60 is generous
    raw = http.get(url, max_bytes=want).content
    name, data = _first_member_prefix(raw)
    lines = data.decode("utf-8", "replace").splitlines()[: limit + 1]
    dest = out_dir / "isin-lei.sample.csv"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files.append(str(dest))
    return {"files": files, "records": len(lines) - 1, "notes": "first rows of %s" % name}
