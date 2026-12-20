"""Fetch usaspending: the USAspending.gov award data archive (prime award transactions).

Source of file names: POST https://api.usaspending.gov/api/v2/bulk_download/list_monthly_files/
(one call per fiscal year and award type, agency "all"). The files themselves live on
files.usaspending.gov as <FY>_All_<Contracts|Assistance>_Full_<date>.zip. That host does not
honour HTTP Range, so:
  limit=N    -> sample mode: take the N most recent fiscal-year files, read only the first
                ~1 MB of each zip over a plain streamed GET and inflate the first CSV member
                with zlib (the result is a truncated CSV, which is fine for a sample).
  limit=None -> every fiscal year FY2001..current, contracts and assistance, full zip each
                (resumable: finished files are skipped; partial downloads resume from .part
                only if the server allows, otherwise restart).
"""

import datetime as dt
import json
import struct
import time
import urllib.request
import zlib
from pathlib import Path

from ofd import http

LIST = "https://api.usaspending.gov/api/v2/bulk_download/list_monthly_files/"
FIRST_FY = 2001  # archive starts at FY2001 (some agencies earlier data is sparse)
TYPES = ["contracts", "assistance"]
SAMPLE_COMPRESSED_BYTES = 1024 * 1024


def _fiscal_year_now():
    t = dt.date.today()
    return t.year + 1 if t.month >= 10 else t.year


def _list(fy, typ):
    # the API's WAF answers 403 to bursts of POSTs; space the calls out and back off on 403
    for wait in (2, 20, 60, 120):
        time.sleep(wait if wait != 2 else 1.5)
        try:
            data = http.request(LIST, json_body={"agency": "all", "fiscal_year": fy, "type": typ}, retries=1).json()
            break
        except http.FetchError as e:
            if e.status != 403:
                raise
    else:
        raise http.FetchError("usaspending API keeps returning 403 (WAF rate limit)", 403, LIST)
    return [m for m in data.get("monthly_files", []) if m.get("fiscal_year") == fy and "_Full_" in m["file_name"]]


def _sample_member(url, dest, want_bytes):
    """Stream the first bytes of a zip and inflate its first member (no Range needed)."""
    http.throttle(url)
    req = urllib.request.Request(url, headers={"User-Agent": http.USER_AGENT, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read(want_bytes)
    if raw[:4] != b"PK\x03\x04":
        raise http.FetchError("not a zip: %s" % url, None, url)
    n, m = struct.unpack("<HH", raw[26:30])
    name = raw[30 : 30 + n].decode("utf-8", "replace")
    body = raw[30 + n + m :]
    d = zlib.decompressobj(-zlib.MAX_WBITS)
    out = d.decompress(body)
    # cut at the last full line so every record in the sample is whole
    out = out[: out.rfind(b"\n") + 1]
    Path(dest).write_bytes(out)
    return name, len(out)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes, rows = [], 0, 0
    jobs = []
    for fy in range(_fiscal_year_now(), FIRST_FY - 1, -1):
        for typ in TYPES:
            jobs += _list(fy, typ)
        if limit is not None and len(jobs) >= limit:
            break
    if limit is not None:
        jobs = jobs[:limit]
    for m in jobs:
        if limit is None:
            dest = out_dir / m["file_name"]
            if not dest.exists():
                info = http.download(m["url"], dest, resume=True)
                nbytes += info["bytes"]
            files.append(str(dest))
        else:
            dest = out_dir / (m["file_name"].replace(".zip", "") + ".sample.csv")
            member, size = _sample_member(m["url"], dest, SAMPLE_COMPRESSED_BYTES)
            nbytes += size
            rows += dest.read_bytes().count(b"\n") - 1
            files.append(str(dest))
    (out_dir / "manifest.json").write_text(json.dumps(jobs, indent=1))
    return {"files": files, "records": rows, "notes": "%d files, %d bytes (sample files are truncated CSV members)" % (len(jobs), nbytes)}
