"""Fetch bybit-public-data: Bybit's public historical market-data archive (public.bybit.com).

Static directory listings of gzipped CSV files:
  trading/<SYMBOL>/<SYMBOL><YYYY-MM-DD>.csv.gz        every derivatives trade, one file per symbol per day (since 2020-03)
  spot/<SYMBOL>/<SYMBOL>-<YYYY-MM>.csv.gz             spot trades, monthly files
  spot_index/<SYMBOL>/...csv.gz                       spot index price klines (inverse contracts)
  premium_index/<SYMBOL>/...csv.gz                    premium index klines
Directory listings are plain HTML link lists; files are saved unchanged.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: BTCUSDT (trading, spot) and BTCUSD (spot_index, premium_index): the N oldest files
                of each, each cut to its first 3 MB; the first 200 KB of each is also gunzipped to <name>.head.csv so it can be inspected
  limit=None -> every file of every symbol under the four directories (resumable: existing files skipped)
                about 2,200 trading symbols; see source.json for volume
"""

import gzip
import re
from pathlib import Path

from ofd import http

BASE = "https://public.bybit.com/"
DIRS = ["trading", "spot", "spot_index", "premium_index"]
SAMPLE = [("trading", "BTCUSDT"), ("spot", "BTCUSDT"), ("spot_index", "BTCUSD"), ("premium_index", "BTCUSD")]
SAMPLE_MAX_BYTES = 3_000_000  # sample mode keeps only the first 3 MB of each gz (a valid gzip prefix)
_LINK = re.compile(r'href="([^"?]+)"')
_FILE = re.compile(r"\.(csv\.gz|csv|zip)$")


def _listing(path):
    html = http.get_text(BASE + path)
    return [h for h in _LINK.findall(html) if not h.startswith(("/", "http", "."))]


def _files(directory, symbol):
    names = [h for h in _listing("%s/%s/" % (directory, symbol)) if _FILE.search(h)]
    return sorted(names)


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
    files, n = [], 0
    if limit is not None:
        targets = [(d, s, limit) for d, s in SAMPLE]
    else:
        targets = []
        for d in DIRS:
            for h in _listing(d + "/"):
                targets.append((d, h.rstrip("/"), None))
    for d, symbol, cap in targets:
        names = _files(d, symbol)
        for name in names[:cap]:
            dest = out_dir / d / symbol / name
            if not dest.exists():
                http.download("%s%s/%s/%s" % (BASE, d, symbol, name), dest, max_bytes=SAMPLE_MAX_BYTES if limit is not None else None)
            files.append(str(dest))
            n += 1
            if limit is not None and name.endswith(".gz"):
                files.append(str(_head(dest)))
    return {"files": files[:60], "records": n, "notes": "%d files downloaded or already present" % n}
