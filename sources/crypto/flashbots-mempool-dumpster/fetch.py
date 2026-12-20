"""Fetch flashbots-mempool-dumpster: Flashbots' Ethereum mempool transaction archive (CC0).

https://mempool-dumpster.flashbots.net/ is a static site. The root page links one index per month
(/ethereum/mainnet/YYYY-MM/index.html); each index lists, per UTC day:
  YYYY-MM-DD.csv.zip          one row per unique pending transaction (timestamp_ms, hash, from, to, value, nonce, gas,
                              fee fields, data_size, 4-byte selector, sources that saw it, inclusion block and delay)
  YYYY-MM-DD.parquet          same plus the raw transaction (about 1 GB a day) - skipped, it is mostly raw hex
  YYYY-MM-DD_sourcelog.csv.zip  per-source first-seen log
  YYYY-MM-DD_summary.txt      human-readable daily statistics

fetch(out_dir, limit=None)
  limit=N    -> sample mode: summaries of the first N days of the first month, plus the first 1.5 MB of the
                transactions CSV of the first day (read inside the remote zip by HTTP Range) saved as .head.csv
  limit=None -> every day's csv.zip, sourcelog zip and summary txt (about 120 MB + 100 MB a day); the parquet files
                are left out (set MEMPOOL_PARQUET=1 to include them). Resumable by skipping existing files.
"""

import os
import re
from pathlib import Path

from ofd import http

BASE = "https://mempool-dumpster.flashbots.net"
_HREF = re.compile(r'href="?([^" >]+)')


def _months():
    html = http.get_text(BASE + "/")
    return sorted(set(re.findall(r"/ethereum/mainnet/(\d{4}-\d{2})/index\.html", html)))


def _day_files(month):
    html = http.get_text("%s/ethereum/mainnet/%s/index.html" % (BASE, month))
    names = sorted({h for h in _HREF.findall(html) if re.match(r"\d{4}-\d{2}-\d{2}.*\.(csv\.zip|parquet|txt)$", h)})
    return names


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    want_parquet = os.environ.get("MEMPOOL_PARQUET") == "1"
    months = _months()
    if limit is not None:
        month = months[0]
        names = [x for x in _day_files(month) if x.endswith("_summary.txt")][: max(1, limit)]
        for name in names:
            dest = out_dir / month / name
            if not dest.exists():
                http.download("%s/ethereum/mainnet/%s/%s" % (BASE, month, name), dest)
            files.append(str(dest))
            n += 1
        first = sorted(x for x in _day_files(month) if re.match(r"\d{4}-\d{2}-\d{2}\.csv\.zip$", x))[0]
        z = http.open_remote_zip("%s/ethereum/mainnet/%s/%s" % (BASE, month, first))
        with z.open(z.namelist()[0]) as fh:
            data = fh.read(1_500_000)
        cut = data.rfind(b"\n")
        head = out_dir / month / (first + ".head.csv")
        head.write_bytes(data[: cut + 1])
        files.append(str(head))
        n += 1
        return {"files": files, "records": n, "notes": "sample: %d summaries and the head of %s" % (len(names), first)}
    for month in months:
        for name in _day_files(month):
            if name.endswith(".parquet") and not want_parquet:
                continue
            dest = out_dir / month / name
            if not dest.exists():
                http.download("%s/ethereum/mainnet/%s/%s" % (BASE, month, name), dest)
            files.append(str(dest))
            n += 1
    return {"files": files[:200], "records": n, "notes": "%d files" % n}
