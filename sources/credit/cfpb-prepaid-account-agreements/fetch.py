"""Fetch cfpb-prepaid-account-agreements: CFPB Prepaid Product Agreements Database (issuer-submitted agreements, fee schedules, disclosures).

Source: https://www.consumerfinance.gov/data-research/prepaid-accounts/download-agreements/
  bulk.zip  (all agreement PDFs, refreshed nightly, folder layout ISSUER/PRODUCT/YYYYMMDD(n)/file.pdf)
  prepaid_metadata_all_agreements.csv (issuer, product, effective date, status, program manager, ...)

CFPB's Akamai edge intermittently answers 403 to scripted clients. The fetcher retries and reports a clear error.

fetch(out_dir, limit=None):
  limit=N    -> sample: Range-read the head of bulk.zip (limit*0.4 MB) and unpack every PDF that is complete inside it;
                also tries the metadata CSV head
  limit=None -> download the whole zip (resumable) and the metadata CSV; unzip PDFs under out_dir/pdf
"""

import struct
import time
import zlib
from pathlib import Path

from ofd import http

BASE = "https://files.consumerfinance.gov/a/assets/prepaid-agreements/"
ZIP_URL = BASE + "bulk.zip"
CSVS = ["prepaid_metadata_all_agreements.csv", "prepaid_metadata_most_recent_agreements.csv"]


def _get_head(nbytes, tries=4):
    last = None
    for i in range(tries):
        try:
            r = http.get(ZIP_URL, max_bytes=nbytes, timeout=300)
            if r.content[:4] == b"PK\x03\x04":
                return r.content
            last = "response was not a zip (%r)" % r.content[:20]
        except http.FetchError as e:
            last = str(e)
        time.sleep(3 * (i + 1))
    raise http.FetchError("CFPB bulk.zip not reachable: %s" % last, None, ZIP_URL)


def unpack_head(blob, out_dir, limit_files=None):
    """Walk local file headers in a truncated zip and write each complete entry."""
    o, n, written = 0, 0, []
    while o + 30 <= len(blob) and blob[o : o + 4] == b"PK\x03\x04":
        _v, flag, meth, _t, _d, _crc, cs, us, nl, el = struct.unpack("<HHHHHIIIHH", blob[o + 4 : o + 30])
        if flag & 8 and cs == 0:
            break  # sizes only in the trailing data descriptor; cannot walk sequentially
        name = blob[o + 30 : o + 30 + nl].decode("utf-8", "replace")
        start = o + 30 + nl + el
        if start + cs > len(blob):
            break
        if not name.endswith("/") and cs:
            data = blob[start : start + cs]
            if meth == 8:
                data = zlib.decompress(data, -15)
            dest = Path(out_dir) / "pdf" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            written.append(str(dest))
            n += 1
            if limit_files and n >= limit_files:
                break
        o = start + cs
    return written


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name in CSVS:
        dest = out_dir / name
        try:
            if limit:
                r = http.get(BASE + name, max_bytes=100000)
                dest.write_bytes(r.content)
            else:
                http.download(BASE + name, dest)
            files.append(str(dest))
        except http.FetchError:
            pass  # CSV is often refused by the edge; the PDF paths in the zip carry issuer/product/date
    if limit:
        blob = _get_head(int(limit * 400000))
        written = unpack_head(blob, out_dir)
        files.extend(written)
        return {
            "files": files,
            "records": len(written),
            "notes": "unpacked %d complete PDFs from the first %d bytes of bulk.zip" % (len(written), len(blob)),
        }
    zpath = out_dir / "bulk.zip"
    for i in range(4):
        try:
            http.download(ZIP_URL, zpath, timeout=1800)
            break
        except http.FetchError:
            time.sleep(10 * (i + 1))
    import zipfile

    if not zpath.exists() or not zipfile.is_zipfile(zpath):
        raise http.FetchError("bulk.zip download failed or incomplete; re-run to resume", None, ZIP_URL)
    n = 0
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            dest = out_dir / "pdf" / info.filename
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(info))
            n += 1
    files.append(str(zpath))
    return {"files": files, "records": n, "notes": "full zip downloaded and unpacked"}
