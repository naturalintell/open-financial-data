"""Fetch hf-mito0o852-ohlcv-1m: mito0o852/OHLCV-1m on Hugging Face.

One-minute OHLCV bars (timestamp, open, high, low, close, volume, ticker) for US-listed tickers, one Parquet file per
month from 1992-01 to 2026-03 under data/ohlcv_YYYY-MM.parquet (411 files, about 87 GB), plus a few small per-ticker
files. The dataset viewer is broken (mixed splits), so the rows API is unavailable.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: README, a manifest (path, bytes, rows) for N monthly files whose row counts are read from the
                Parquet footer over HTTP Range requests (rows are counted, not decoded), and the smallest monthly Parquet file saved raw (about 22 MB)
  limit=None -> every Parquet file under data/ (resumable: existing files are skipped), about 87 GB
Parquet needs a third-party reader, so files are saved raw.
"""

import re
import struct
from pathlib import Path

from ofd import http
from ofd.kit import huggingface

DS = "mito0o852/OHLCV-1m"


class _Thrift:
    """Just enough Thrift compact protocol to skip structs and read FileMetaData.num_rows."""

    def __init__(self, b):
        self.b, self.i = b, 0

    def byte(self):
        v = self.b[self.i]
        self.i += 1
        return v

    def varint(self):
        r = sh = 0
        while True:
            c = self.byte()
            r |= (c & 0x7F) << sh
            sh += 7
            if not c & 0x80:
                return r

    def zigzag(self):
        n = self.varint()
        return (n >> 1) ^ -(n & 1)

    def skip(self, t):
        if t in (1, 2):
            return
        if t == 3:
            self.i += 1
        elif t in (4, 5, 6):
            self.zigzag()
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
            while True:
                h = self.byte()
                if h == 0:
                    return
                if h >> 4 == 0:
                    self.zigzag()
                self.skip(h & 15)


def parquet_num_rows(url):
    """Row count of a remote Parquet file from its footer (last 64 KB over a Range request)."""
    tail = http.get(url, headers={"Range": "bytes=-65536"}).content
    flen = struct.unpack("<I", tail[-8:-4])[0]
    if flen + 8 > len(tail):
        tail = http.get(url, headers={"Range": "bytes=-%d" % (flen + 8)}).content
    t = _Thrift(tail[-8 - flen : -8])
    last = 0
    while True:
        h = t.byte()
        if h == 0:
            return None
        ft, d = h & 15, h >> 4
        fid = t.zigzag() if d == 0 else last + d
        last = fid
        if fid == 3 and ft == 6:  # FileMetaData.num_rows (i64)
            return t.zigzag()
        t.skip(ft)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tree = huggingface.list_files(DS)
    pq = sorted((x for x in tree if x["path"].endswith(".parquet")), key=lambda x: x["path"])
    monthly = [x for x in pq if re.match(r"data/ohlcv_\d{4}-\d{2}\.parquet$", x["path"])]
    readme = out_dir / "README.md"
    if not readme.exists():
        http.download(huggingface.resolve_url(DS, "README.md"), readme)
    files = [str(readme)]
    if limit is not None:
        n = max(1, limit)
        step = max(1, len(monthly) // n)
        picks = monthly[::step][:n]
        lines = ["path,bytes,rows"]
        rows = 0
        for x in picks:
            r = parquet_num_rows(huggingface.resolve_url(DS, x["path"]))
            lines.append("%s,%d,%s" % (x["path"], x["size"], r))
            rows += r or 0
        man = out_dir / "monthly_row_counts.csv"
        man.write_text("\n".join(lines) + "\n")
        files.append(str(man))
        small = sorted(pq, key=lambda x: x["size"])  # smallest monthly file, about 22 MB
        if small:
            dest = out_dir / small[0]["path"]
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                http.download(huggingface.resolve_url(DS, small[0]["path"]), dest)
            files.append(str(dest))
        return {
            "files": files,
            "records": rows,
            "notes": "row counts of %d of %d monthly files via Parquet footers; %.1f GB in the repo"
            % (len(picks), len(monthly), sum(x["size"] for x in pq) / 1e9),
        }
    for x in pq:
        dest = out_dir / x["path"]
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            http.download(huggingface.resolve_url(DS, x["path"]), dest)
        files.append(str(dest))
    return {"files": files[:200], "records": len(pq), "notes": "%d parquet files" % len(pq)}
