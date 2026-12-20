"""Fetch nhtsa-complaints-recalls: NHTSA Office of Defects Investigation flat files: consumer safety complaints
(1995-present, with free-text narratives and manufacturer/make/model/component), safety recalls (Part 573 reports with
manufacturer, defect and remedy text), and defect investigations.

Static tab-delimited files under https://static.nhtsa.gov/odi/ffdd/ (no key; the server does NOT support Range, so a
sample reads only the first bytes of each zip and inflates the first zip member as a stream).
Record layouts are in the *.txt documentation files, which are saved too.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first 3 MB of each zip, first N lines of the first member
  limit=None -> every zip + documentation file complete (resumable)
"""

import zlib
from pathlib import Path

from ofd import http

B = "https://static.nhtsa.gov/odi/ffdd/"
ZIPS = ["cmpl/FLAT_CMPL.zip", "rcl/FLAT_RCL_POST_2010.zip", "rcl/FLAT_RCL_PRE_2010.zip", "inv/FLAT_INV.zip"]
DOCS = ["cmpl/CMPL.txt", "rcl/RCL.txt", "inv/INV.txt"]


def first_member_lines(raw, n):
    """Inflate the first member of a (possibly truncated) zip held in `raw` and return up to n lines."""
    if raw[:4] != b"PK\x03\x04":
        raise ValueError("not a zip local header")
    nlen = int.from_bytes(raw[26:28], "little")
    elen = int.from_bytes(raw[28:30], "little")
    method = int.from_bytes(raw[8:10], "little")
    body = raw[30 + nlen + elen :]
    name = raw[30 : 30 + nlen].decode("utf-8", "replace")
    data = zlib.decompressobj(-15).decompress(body) if method == 8 else body
    lines = data.split(b"\n")[:n]
    return name, b"\n".join(lines) + b"\n", len(lines)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for rel in DOCS:
        dest = out_dir / Path(rel).name
        if not dest.exists():
            http.download(B + rel, dest)
        files.append(str(dest))
    for rel in ZIPS:
        name = Path(rel).name
        if limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(B + rel, dest, timeout=600)
            files.append(str(dest))
            continue
        raw = http.get(B + rel, max_bytes=3 * 1024 * 1024).content
        member, data, n = first_member_lines(raw, limit)
        dest = out_dir / (name[:-4] + "_" + Path(member).name)
        dest.write_bytes(data)
        files.append(str(dest))
        rows += n
    return {"files": files, "records": rows, "notes": "%d files" % len(files)}
