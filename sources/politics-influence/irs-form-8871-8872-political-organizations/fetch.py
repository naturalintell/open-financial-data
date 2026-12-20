"""Fetch irs-form-8871-8872-political-organizations: IRS Political Organization Filing and Disclosure (Section 527) bulk data.

The IRS publishes every electronically filed Form 8871 (527 organization registrations, including officers/directors and related
entities) and Form 8872 (periodic contribution and expenditure reports) as one pipe-delimited text file inside a zip, refreshed every
Saturday:  https://forms.irs.gov/app/pod/dataDownload/fullData   (~370 MB zip, no Range support, keyless)
Record types (first field, pipe delimited; layout zip at https://forms.irs.gov/app/pod/dataDownload/dataLayout): Form 8871 base
records and their directors / officers / highly compensated employees and related entities, then Form 8872 base records with Schedule A
(contributions: contributor name, address, employer, occupation, amount) and Schedule B (expenditures: recipient, purpose, amount).

fetch(out_dir, limit=None)
  limit=N    -> stream the first ~6 MB of the zip, inflate the first data member on the fly and keep the first ~N*400 bytes of
                complete lines (plus the layout member), no full download
  limit=None -> download the whole zip (resumable) and keep it as-is
"""

import struct
import zlib
from pathlib import Path

from ofd import http

URL = "https://forms.irs.gov/app/pod/dataDownload/fullData"
HEAD_BYTES = 6_000_000
BYTES_PER_LINE = 400


def _stream_members(raw):
    """Yield (name, inflated_bytes) for each member of a (possibly truncated) zip stream, using local headers only."""
    pos = 0
    while pos + 30 <= len(raw) and raw[pos : pos + 4] == b"PK\x03\x04":
        _, _, flags, method, _, _, _, csize, usize, nlen, elen = struct.unpack("<IHHHHHIIIHH", raw[pos : pos + 30])
        name = raw[pos + 30 : pos + 30 + nlen].decode("utf-8", errors="replace")
        start = pos + 30 + nlen + elen
        if method != 8:
            return
        d = zlib.decompressobj(-zlib.MAX_WBITS)
        out = d.decompress(raw[start:])
        yield name, out
        if not d.eof:
            return  # truncated inside this member
        pos = len(raw) - len(d.unused_data)
        if flags & 8:  # skip the trailing data descriptor (optional signature + crc + sizes)
            pos += 16 if raw[pos : pos + 4] == b"PK\x07\x08" else 12


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "pofd_full_data.zip"
        http.download(URL, dest, timeout=1800)
        return {"files": [str(dest)], "records": 0, "notes": "full zip downloaded; records not counted"}
    raw = http.get(URL, max_bytes=HEAD_BYTES, timeout=300).content
    files, lines = [], 0
    for name, data in _stream_members(raw):
        if len(data) < 1000:
            continue
        cap = limit * BYTES_PER_LINE
        text = data[:cap]
        if len(data) > cap and b"\n" in text:
            text = text[: text.rfind(b"\n") + 1]
        dest = out_dir / (Path(name).name + ".sample.txt")
        dest.write_bytes(text)
        files.append(str(dest))
        lines += text.count(b"\n")
    return {"files": files, "records": lines, "notes": "first lines of the pipe-delimited full data file (record types H,1-4,A,D,E)"}
