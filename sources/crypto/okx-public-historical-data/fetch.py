"""Fetch okx-public-historical-data: OKX's official historical market-data download service.

Discovery is a keyless official REST endpoint (docs-v5, "Get historical market data"):
  GET https://www.okx.com/api/v5/public/market-data-history
      ?module=1|2|3|4|5|6|11 &instType=SPOT|SWAP|FUTURES|OPTION
      &instIdList=<id>|ANY (SPOT)  or  instFamilyList=<family>|ANY (others)
      &dateAggrType=daily &begin=<ms> &end=<ms>        (window at most 10 days)
It returns direct links to zip files on static.okx.com/cdn/okex/traderecords/..., e.g.
  trades/daily/20240101/allspot-trades-2024-01-01.zip   (every spot trade of the day, all instruments)
module: 1 tick-by-tick trades, 2 one-minute candlesticks, 3 funding rate (SWAP only), 4 400-level order book,
5 5000-level order book, 6 50-level order book (deprecated), 11 borrowing rate. ANY (all instruments in one
daily zip) is supported for modules 1, 2, 3 and 11 only.

fetch(out_dir, limit=None)
  limit=N    -> sample mode, N days: SPOT BTC-USDT trades (whole zips), SPOT ANY candlesticks (whole zip),
                SWAP ANY funding rates (whole zip), plus the first 1.5 MB of one member of the huge allspot-trades
                zip, read through HTTP Range and saved as .head.csv
  limit=None -> every ANY daily file for modules 1, 2, 3 and all four instrument types, from 2020-06-01 to today
                (resumable: existing files skipped). Order-book modules 4/5 are per instrument and huge; set
                env OKX_ORDERBOOK_FAMILIES=BTC-USDT,ETH-USDT to add module 4 for those instruments.
"""

import datetime as dt
import os
import time
from pathlib import Path

from ofd import http

API = "https://www.okx.com/api/v5/public/market-data-history"
WINDOW_DAYS = 8
START = dt.date(2020, 6, 1)
SAMPLE_START = dt.date(2024, 1, 1)


def _ms(d):
    return int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp() * 1000)


def _links(module, inst_type, ident, begin, end):
    """Return [(filename, url, sizeMB)] for the daily files in [begin, end] (<= 10 days)."""
    key = "instIdList" if inst_type == "SPOT" else "instFamilyList"
    params = {"module": module, "instType": inst_type, key: ident, "dateAggrType": "daily", "begin": _ms(begin), "end": _ms(end)}
    time.sleep(0.6)  # documented limit is 5 requests / 2 s per IP
    try:
        r = http.get_json(API, params=params, retries=6)
    except http.FetchError as e:
        if e.status == 400:  # unsupported combination (for example funding rates for SPOT)
            return []
        raise
    out = []
    for item in r.get("data", []):
        for det in item.get("details", []):
            for g in det.get("groupDetails", []):
                out.append((g["filename"], g["url"], float(g.get("sizeMB") or 0)))
    return out


def _save(url, name, out_dir, sub, files):
    dest = Path(out_dir) / sub / name
    if not dest.exists():
        http.download(url.split("?")[0], dest)
    files.append(str(dest))
    return dest


def _head_member(url, name, out_dir, sub, files, nbytes=1_500_000):
    """Read the first bytes of the first CSV in a remote zip without downloading the zip."""
    z = http.open_remote_zip(url.split("?")[0])
    member = z.namelist()[0]
    with z.open(member) as fh:
        data = fh.read(nbytes)
    cut = data.rfind(b"\n")
    dest = Path(out_dir) / sub / (name + ".head.csv")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data[: cut + 1] if cut > 0 else data)
    files.append(str(dest))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        begin, end = SAMPLE_START, SAMPLE_START + dt.timedelta(days=max(1, min(limit, 8)) - 1)
        plan = [(1, "SPOT", "BTC-USDT", True), (2, "SPOT", "ANY", True), (3, "SWAP", "ANY", True)]
        for module, inst, ident, whole in plan:
            for name, url, mb in _links(module, inst, ident, begin, end)[: (1 if module == 2 else limit)]:
                _save(url, name, out_dir, "m%d/%s" % (module, inst.lower()), files)
                n += 1
        big = _links(1, "SPOT", "ANY", begin, begin)
        if big:
            _head_member(big[0][1], big[0][0], out_dir, "m1/spot", files)
            n += 1
        return {"files": files, "records": n, "notes": "%d files (sample window %s..%s)" % (n, begin, end)}

    today = dt.date.today()
    jobs = []
    for module in (1, 2, 3):
        for inst in ("SPOT", "SWAP", "FUTURES", "OPTION"):
            jobs.append((module, inst, "ANY"))
    for fam in [f for f in os.environ.get("OKX_ORDERBOOK_FAMILIES", "").split(",") if f]:
        for inst in ("SPOT", "SWAP", "FUTURES"):
            jobs.append((4, inst, fam))
    total = 0.0
    for module, inst, ident in jobs:
        d = START
        while d <= today:
            e = min(d + dt.timedelta(days=WINDOW_DAYS), today)
            for name, url, mb in _links(module, inst, ident, d, e):
                dest = Path(out_dir) / ("m%d" % module) / inst.lower() / name
                if not dest.exists():
                    http.download(url.split("?")[0], dest)
                files.append(str(dest))
                total += mb
                n += 1
            d = e + dt.timedelta(days=1)
    return {"files": files[:200], "records": n, "notes": "%d files, %.0f MB zipped" % (n, total)}
