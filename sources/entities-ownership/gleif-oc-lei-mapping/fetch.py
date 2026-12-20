"""Fetch gleif-oc-lei-mapping: GLEIF's OpenCorporates-ID to LEI relationship file.

One row per LEI with the OpenCorporates identifier (jurisdiction_code/company_number), published
by GLEIF at mapping.gleif.org. The API lists the newest file; it has no HTTP Range support, so
sample mode streams the first few hundred KB and inflates that prefix with zlib.

fetch(out_dir, limit=None)
  limit=N    -> first ~N CSV rows
  limit=None -> the latest complete zip (resumable)
"""

import json
import struct
import zlib
from pathlib import Path

from ofd import http

LATEST = "https://mapping.gleif.org/api/v2/oc-lei/latest"


def _first_member_prefix(zip_prefix):
    if zip_prefix[:4] != b"PK\x03\x04":
        raise http.FetchError("response is not a zip file")
    method = struct.unpack("<H", zip_prefix[8:10])[0]
    nlen, elen = struct.unpack("<HH", zip_prefix[26:30])
    body = zip_prefix[30 + nlen + elen :]
    name = zip_prefix[30 : 30 + nlen].decode("utf-8", "replace")
    if method == 0:
        return name, body
    return name, zlib.decompressobj(-zlib.MAX_WBITS).decompress(body)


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
    raw = http.get(url, max_bytes=max(8192, limit * 30)).content
    name, data = _first_member_prefix(raw)
    lines = data.decode("utf-8", "replace").splitlines()[: limit + 1]
    dest = out_dir / "oc-lei.sample.csv"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files.append(str(dest))
    return {"files": files, "records": len(lines) - 1, "notes": "first rows of %s" % name}
