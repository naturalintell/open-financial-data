"""Fetch coinbase-exchange-public-trades-api: every public trade on Coinbase Exchange (formerly GDAX) since 2014.

Keyless REST endpoints on https://api.exchange.coinbase.com (public market data, 10 requests/s per IP):
  GET /products                          847 products including delisted ones
  GET /products/{id}/trades?limit=1000&after={n}   trades with trade_id < n, newest first (ids are sequential per product)
  GET /products/{id}/candles?granularity=86400     daily OHLCV (300 rows per call)
Trade ids are dense integers 1..N per product, so the history is paged in fixed windows of 1000 ids:
the page for `after=1000*k` holds trade ids 1000*(k-1) .. 1000*k-1. File names are deterministic, so the run is resumable.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: products.json, the oldest N pages of BTC-USD trades (from trade id 1), N pages of ETH-USD trades,
                and the daily candles of BTC-USD
  limit=None -> every product: find the newest trade id with limit=1, then page down through all windows (several million requests;
                BTC-USD alone is over a million pages). Pages are raw JSON arrays, one file per page.
"""

import json
import time
from pathlib import Path

from ofd import http

API = "https://api.exchange.coinbase.com"
PAGE = 1000


def _get(path, params=None):
    time.sleep(0.12)  # stay under the documented 10 requests/s public limit
    return http.get_json(API + path, params=params, retries=6)


def _page(out_dir, product, k, files):
    dest = Path(out_dir) / "trades" / product / ("%010d.json" % (k * PAGE))
    if not dest.exists():
        data = _get("/products/%s/trades" % product, {"limit": PAGE, "after": k * PAGE})
        if not data:
            return 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(data, separators=(",", ":")))
    files.append(str(dest))
    return 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    products = _get("/products")
    (out_dir / "products.json").write_text(json.dumps(products, indent=1))
    files.append(str(out_dir / "products.json"))
    if limit is not None:
        for product in ("BTC-USD", "ETH-USD"):
            for k in range(1, max(1, limit) + 1):
                n += _page(out_dir, product, k, files)
        c = _get("/products/BTC-USD/candles", {"granularity": 86400})
        (out_dir / "BTC-USD-candles-1d.json").write_text(json.dumps(c))
        files.append(str(out_dir / "BTC-USD-candles-1d.json"))
        return {"files": files, "records": n * PAGE, "notes": "%d trade pages of up to %d trades; %d products" % (n, PAGE, len(products))}
    for p in products:
        pid = p["id"]
        newest = _get("/products/%s/trades" % pid, {"limit": 1})
        if not newest:
            continue
        top = newest[0]["trade_id"]
        for k in range(1, top // PAGE + 2):
            n += _page(out_dir, pid, k, files)
        files = files[-200:]
    return {"files": files, "records": n * PAGE, "notes": "%d trade pages" % n}
