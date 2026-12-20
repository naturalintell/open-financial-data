"""Fetch ferc-eqr-transactions: FERC Electric Quarterly Report (EQR) market transactions and contracts.

Every FERC-jurisdictional power seller files an EQR each quarter: all wholesale electricity contracts
and every transaction (product, point of delivery, quantity, price, counterparties) since 2013Q3.
FERC's own viewer (eqrreportviewer.ferc.gov) needs a session, so this source uses the public
Catalyst Cooperative PUDL archive of the same filings, cleaned and stored as one Parquet file per
quarter on an open S3 bucket (licence CC-BY-4.0):
  https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/ferceqr/
      core_ferceqr__transactions/{YYYY}q{N}.parquet      (about 5.4 billion rows, 114 GB, 2013Q3-present)
      core_ferceqr__contracts/{YYYY}q{N}.parquet
      core_ferceqr__quarterly_identity/{YYYY}q{N}.parquet (filer identity and contacts)
      core_ferceqr__quarterly_index_pub/{YYYY}q{N}.parquet
      datapackage.json                                   (column schema, licence, provenance)
The bucket listing (S3 ListObjectsV2, XML) is keyless.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: datapackage.json, a listing/row-count manifest of every transactions file
                (row counts come from each Parquet footer, one 8-byte plus footer Range read each), and
                the contracts, identity and index_pub files for the N newest quarters
  limit=None -> everything above plus every transactions Parquet file (114 GB), resumable
Parquet needs pyarrow/duckdb to read; files are saved raw.
"""

import json
import re
import struct
import urllib.parse
from pathlib import Path

from ofd import http

BUCKET = "https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop"
PREFIX = "ferceqr/"
TABLES = ["core_ferceqr__contracts", "core_ferceqr__quarterly_identity", "core_ferceqr__quarterly_index_pub", "core_ferceqr__transactions"]


def _list(prefix):
    keys, token = [], None
    while True:
        params = {"list-type": 2, "prefix": prefix, "max-keys": 1000}
        if token:
            params["continuation-token"] = token
        xml = http.get_text(BUCKET + "/", params=params)
        keys += [(k, int(s)) for k, s in re.findall(r"<Key>([^<]*)</Key>.*?<Size>(\d+)</Size>", xml, re.S)]
        m = re.search(r"<NextContinuationToken>([^<]*)</NextContinuationToken>", xml)
        if not m or "<IsTruncated>true" not in xml:
            return keys
        token = m.group(1)


# --- minimal Thrift compact-protocol reader, just enough to get num_rows from a Parquet footer ---
class _T:
    def __init__(self, b):
        self.b, self.i = b, 0

    def byte(self):
        v = self.b[self.i]
        self.i += 1
        return v

    def varint(self):
        r = sh = 0
        while True:
            b = self.byte()
            r |= (b & 0x7F) << sh
            sh += 7
            if not b & 0x80:
                return r

    def zz(self):
        v = self.varint()
        return (v >> 1) ^ -(v & 1)

    def skip(self, t):
        if t in (1, 2):
            return
        if t == 3:
            self.i += 1
        elif t in (4, 5, 6):
            self.zz()
        elif t == 7:
            self.i += 8
        elif t == 8:
            n = self.varint()
            self.i += n
        elif t in (9, 10):
            h = self.byte()
            n, et = h >> 4, h & 15
            if n == 15:
                n = self.varint()
            for _ in range(n):
                self.skip(et)
        elif t == 12:
            self.struct(())
        else:
            raise ValueError("thrift type %d" % t)

    def struct(self, want):
        last, out = 0, {}
        while True:
            h = self.byte()
            if h == 0:
                return out
            d, t = h >> 4, h & 15
            fid = last + d if d else self.zz()
            last = fid
            if fid in want and t in (4, 5, 6):
                out[fid] = self.zz()
            else:
                self.skip(t)


def parquet_rows(url, size):
    tail = http.get(url, headers={"Range": "bytes=%d-%d" % (size - 8, size - 1)}, accept_gzip=False).content
    if tail[4:] != b"PAR1":
        raise ValueError("not a parquet file: %s" % url)
    n = struct.unpack("<I", tail[:4])[0]
    foot = http.get(url, headers={"Range": "bytes=%d-%d" % (size - 8 - n, size - 9)}, accept_gzip=False).content
    return _T(foot).struct((3,)).get(3)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    dp = out_dir / "datapackage.json"
    http.download(BUCKET + "/ferceqr/datapackage.json", dp)
    files.append(str(dp))
    listing = {t: sorted(_list(PREFIX + t + "/")) for t in TABLES}
    manifest = []
    for t in TABLES:
        for key, size in listing[t]:
            manifest.append({"table": t, "key": key, "bytes": size})
    tx = [m for m in manifest if m["table"] == "core_ferceqr__transactions"]
    for m in tx if limit is None else tx[-limit:]:
        m["rows"] = parquet_rows(BUCKET + "/" + m["key"], m["bytes"])
    mf = out_dir / "manifest.json"
    mf.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    files.append(str(mf))
    n = 0
    for t in TABLES:
        items = listing[t]
        if t == "core_ferceqr__transactions" and limit is not None:
            continue  # 114 GB in total; sample mode keeps only the manifest with row counts
        for key, size in items if limit is None else items[-limit:]:
            dest = out_dir / t / Path(key).name
            if not dest.exists():
                http.download(BUCKET + "/" + urllib.parse.quote(key), dest)
            files.append(str(dest))
            n += 1
    rows = sum(m.get("rows", 0) for m in tx)
    return {
        "files": files[:40],
        "records": rows or n,
        "notes": "%d parquet files fetched; transactions rows counted from footers: %d" % (n, rows),
    }
