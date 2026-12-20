"""Fetch cboe-cfe-futures-statistics: Cboe Futures Exchange (CFE) daily volume and open interest history.

Cboe publishes two static CSVs under https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/ :
  cfevoloi.csv   daily volume and open interest for every CFE product since 2004-03 (VIX futures and options, variance,
                 Mini-VIX, bitcoin and ether futures, Ameribor, high-yield and IG bond index futures, gas-at-the-pump...)
  cfe_daily_settlement_window_executed_volume.csv   VIX futures volume executed in the daily settlement window
Both are overwritten daily, so each run keeps a dated copy next to the raw file.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files (both are under 1 MB, so N only matters if N=1)
  limit=None -> both files
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/"
FILES = ["cfevoloi.csv", "cfe_daily_settlement_window_executed_volume.csv"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.date.today().isoformat()
    files, rows = [], 0
    for name in FILES[:limit] if limit else FILES:
        dest = out_dir / name
        http.download(BASE + name, dest, retries=3, resume=False)
        files.append(str(dest))
        rows += max(sum(1 for _ in open(dest, "rb")) - 2, 0)
        (out_dir / ("%s.%s" % (name, stamp))).write_bytes(dest.read_bytes())
    return {"files": files, "records": rows, "notes": "%d files" % len(files)}
