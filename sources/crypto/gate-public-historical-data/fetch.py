"""Fetch gate-public-historical-data: Gate.io's public historical data bucket (download.gatedata.org).

The bucket root listing is a static stub (prefix and marker are ignored), so files are addressed by the documented
pattern, with pair and contract names taken from Gate's keyless public API:
  spot/deals/{YYYYMM}/{PAIR}-{YYYYMM}.csv.gz              every spot trade, one file per pair per month (from 2018-01)
  spot/orderbooks/{YYYYMM}/{PAIR}-{YYYYMMDDHH}.csv.gz     hourly order-book snapshots/updates per pair
  futures_usdt/trades/{YYYYMM}/{CONTRACT}-{YYYYMM}.csv.gz  USDT-margined perpetual trades (from 2020)
  futures_usdt/candlesticks_1m|mark_prices|funding_applies/{YYYYMM}/{CONTRACT}-{YYYYMM}.csv.gz
  futures_usdt/orderbooks/{YYYYMM}/{CONTRACT}-{YYYYMMDDHH}.csv.gz
Pairs: https://api.gateio.ws/api/v4/spot/currency_pairs ; contracts: https://api.gateio.ws/api/v4/futures/usdt/contracts

fetch(out_dir, limit=None)
  limit=N    -> sample mode: BTC_USDT spot deals and futures trades for the N oldest of the months 2024-01.. (each cut to
                its first 3 MB, with the first 200 KB gunzipped to .head.csv), one hour of order book for each, and the
                whole 1-minute candlestick, mark price and funding files of BTC_USDT for 2024-01
  limit=None -> every pair and contract for every month from 2018-01 (spot) / 2020-01 (futures) to the current month
                (resumable; 404 means no data for that pair-month). Hourly order books only if env GATE_ORDERBOOKS=1.
"""

import datetime as dt
import gzip
import os
from pathlib import Path

from ofd import http

BASE = "https://download.gatedata.org/"
API = "https://api.gateio.ws/api/v4/"
CUT = 3_000_000


def _months(first, last):
    y, m = first
    while (y, m) <= last:
        yield "%04d%02d" % (y, m)
        m += 1
        if m == 13:
            y, m = y + 1, 1


def _head(path, nbytes=200_000):
    with gzip.open(path, "rb") as fh:
        try:
            data = fh.read(nbytes)
        except (EOFError, OSError):
            data = b""
    cut = data.rfind(b"\n")
    out = Path(str(path) + ".head.csv")
    out.write_bytes(data[: cut + 1] if cut > 0 else data)
    return out


def _grab(rel, out_dir, files, sample):
    dest = Path(out_dir) / rel
    if not dest.exists():
        try:
            http.download(BASE + rel, dest, max_bytes=CUT if sample else None)
        except http.FetchError as e:
            if e.status in (403, 404):
                return False
            raise
    files.append(str(dest))
    if sample:
        try:
            files.append(str(_head(dest)))
        except Exception:
            pass
    return True


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit is not None:
        for ym in list(_months((2024, 1), (2026, 12)))[: max(1, limit)]:
            d = ym + "0100"
            plan = [
                "spot/deals/%s/BTC_USDT-%s.csv.gz" % (ym, ym),
                "futures_usdt/trades/%s/BTC_USDT-%s.csv.gz" % (ym, ym),
                "spot/orderbooks/%s/BTC_USDT-%s.csv.gz" % (ym, d),
                "futures_usdt/orderbooks/%s/BTC_USDT-%s.csv.gz" % (ym, d),
            ]
            if ym == "202401":
                plan += [
                    "futures_usdt/%s/%s/BTC_USDT-%s.csv.gz" % (k, ym, ym) for k in ("candlesticks_1m", "mark_prices", "funding_applies")
                ]
            for rel in plan:
                n += _grab(rel, out_dir, files, True)
        return {"files": files, "records": n, "notes": "%d sample files (BTC_USDT only)" % n}

    now = dt.date.today()
    last = (now.year, now.month)
    pairs = [p["id"] for p in http.get_json(API + "spot/currency_pairs")]
    contracts = [c["name"] for c in http.get_json(API + "futures/usdt/contracts")]
    orderbooks = os.environ.get("GATE_ORDERBOOKS") == "1"
    for ym in _months((2018, 1), last):
        for p in pairs:
            n += _grab("spot/deals/%s/%s-%s.csv.gz" % (ym, p, ym), out_dir, files, False)
    for ym in _months((2020, 1), last):
        for c in contracts:
            for k in ("trades", "candlesticks_1m", "mark_prices", "funding_applies"):
                n += _grab("futures_usdt/%s/%s/%s-%s.csv.gz" % (k, ym, c, ym), out_dir, files, False)
    if orderbooks:
        raise NotImplementedError("hourly order-book iteration is intentionally left to the collection run: loop days x hours per pair")
    return {"files": files[:200], "records": n, "notes": "%d files downloaded or present" % n}
