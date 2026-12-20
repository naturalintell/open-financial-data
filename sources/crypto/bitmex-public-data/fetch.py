"""Fetch bitmex-public-data: BitMEX's public historical market-data archive (public.bitmex.com).

One gzipped CSV per day, all instruments of the day in the file:
  data/trade/YYYYMMDD.csv.gz   every trade on BitMEX since 2014-11-22 (symbol, side, size, price, trdMatchID, ...)
  data/quote/YYYYMMDD.csv.gz   every top-of-book bid/ask update since 2014-11-22
The bucket also holds data/porl/ (proof-of-reserves liability snapshots: lists of hashed account ids with balances);
those are not fetched because they are hash lists, not market data.
Keys are listed with the bucket's S3 REST listing (anonymous, 1000 keys per page; a delimiter is required to get
XML) and downloaded unchanged from https://public.bitmex.com/<key>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest files over 100 KB of each of trade and quote, each cut to its first 3 MB (a valid gzip
                prefix), and the first 200 KB gunzipped to <name>.head.csv for inspection
  limit=None -> every trade and quote file, oldest first (resumable: complete files are skipped)
                about 380 GB gzipped
"""

import gzip
import re
from pathlib import Path

from ofd import http

BASE = "https://public.bitmex.com/"
KINDS = ["trade", "quote"]
SAMPLE_MAX_BYTES = 3_000_000
_KEY = re.compile(r"<Contents><Key>(.*?)</Key>.*?<Size>(\d+)</Size>", re.S)


def list_keys(prefix):
    marker = None
    while True:
        params = {"prefix": prefix, "delimiter": "~", "max-keys": 1000}
        if marker:
            params["marker"] = marker
        xml = http.get_text(BASE, params=params)
        rows = _KEY.findall(xml)
        for key, size in rows:
            if key.endswith(".csv.gz"):
                yield key, int(size)
        if "<IsTruncated>true</IsTruncated>" not in xml or not rows:
            return
        marker = rows[-1][0]


def _head(path, nbytes=200_000):
    with gzip.open(path, "rb") as fh:
        try:
            data = fh.read(nbytes)
        except EOFError:
            data = b""
    cut = data.rfind(b"\n")
    out = Path(str(path) + ".head.csv")
    out.write_bytes(data[: cut + 1] if cut > 0 else data)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, total = [], 0, 0
    for kind in KINDS:
        keys = sorted(list_keys("data/%s/" % kind))
        if limit is not None:
            keys = [k for k in keys if k[1] > 100_000][-limit:]  # skip the near-empty tail files
        for key, size in keys:
            dest = out_dir / key
            if limit is not None:
                http.download(BASE + key, dest, max_bytes=SAMPLE_MAX_BYTES)
                files.append(str(dest))
                files.append(str(_head(dest)))
            else:
                if not (dest.exists() and dest.stat().st_size == size):
                    http.download(BASE + key, dest)
                files.append(str(dest))
            n += 1
            total += size
    return {"files": files[:60], "records": n, "notes": "%d daily files, %.2f GB gzipped on the server" % (n, total / 1e9)}
