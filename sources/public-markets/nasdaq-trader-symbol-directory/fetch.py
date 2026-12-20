"""Fetch nasdaq-trader-symbol-directory: Nasdaq Trader reference-data files.

Snapshots (saved under snapshots/<YYYY-MM-DD>/):
  nasdaqlisted.txt, otherlisted.txt, nasdaqtraded.txt, bondslist.txt  - US securities directories
  options.txt                                                          - every listed option root (92 MB)
  tradehalts.xml                                                       - current halts RSS feed
History (daily Reg SHO threshold securities lists, Nasdaq-listed, back to at least 2009-03):
  regsho/nasdaqth{YYYYMMDD}.txt

fetch(out_dir, limit=None)
  limit=N    -> sample mode: all small snapshots, options.txt cut at 1 MB, N most recent threshold lists
  limit=None -> full snapshots (resumable per day) and every threshold list back to START
"""

import datetime as dt
from pathlib import Path

from ofd import http

BASE = "https://www.nasdaqtrader.com/dynamic/symdir/"
SNAPSHOTS = ["nasdaqlisted.txt", "otherlisted.txt", "nasdaqtraded.txt", "bondslist.txt", "options.txt"]
HALTS = "https://www.nasdaqtrader.com/rss.aspx?feed=tradehalts"
START = dt.date(2009, 3, 2)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    today = dt.date.today().isoformat()
    snap = out_dir / "snapshots" / today
    snap.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for name in SNAPSHOTS:
        dest = snap / name
        if not dest.exists():
            cap = 1_000_000 if (limit is not None and name == "options.txt") else None
            http.download(BASE + name, dest, max_bytes=cap)
        files.append(str(dest))
        rows += dest.read_bytes().count(b"\n")
    halts = snap / "tradehalts.xml"
    if not halts.exists():
        halts.write_bytes(http.get(HALTS).content)
    files.append(str(halts))
    # daily Reg SHO threshold lists
    (out_dir / "regsho").mkdir(exist_ok=True)
    day, n = dt.date.today(), 0
    while day >= START and (limit is None or n < limit):
        if day.weekday() < 5:
            dest = out_dir / "regsho" / ("nasdaqth%s.txt" % day.strftime("%Y%m%d"))
            if dest.exists():
                n += 1
            else:
                try:
                    r = http.get(BASE + "regsho/nasdaqth%s.txt" % day.strftime("%Y%m%d"), retries=1)
                    if r.content.startswith(b"Symbol|"):  # missing days redirect to an HTML error page
                        dest.write_bytes(r.content)
                        rows += r.content.count(b"\n")
                        files.append(str(dest))
                        n += 1
                except http.FetchError as e:
                    if e.status not in (302, 403, 404):
                        raise
        day -= dt.timedelta(days=1)
    return {"files": files[:30], "records": rows, "notes": "snapshots + %d threshold lists" % n}
