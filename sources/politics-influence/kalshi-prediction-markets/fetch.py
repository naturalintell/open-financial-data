"""Fetch kalshi-prediction-markets: Kalshi (CFTC-regulated) event-contract metadata, daily price candlesticks and trades.

The Trade API market-data endpoints are keyless:
  GET /series                         every contract family (KXFED = Fed target rate, KXCPI, KXGDP, KXBTC, ...), with category,
                                      settlement source and contract-terms PDF
  GET /events?series_ticker=&with_nested_markets=true   events with their markets (strikes, rules text, result, volume, open interest)
  GET /historical/markets?series_ticker=  markets already archived beyond the live cutoff (series with live events return one status per call)
  GET /series/{s}/markets/{m}/candlesticks            OHLC of yes bid/ask/price, volume, open interest (period_interval minutes)
  GET /markets/trades?ticker=         every public trade (price, count, taker side, timestamp)

Output (JSON lines): series.jsonl, events/<series>.jsonl, candles/<market>.json, trades/<market>.jsonl
Only finance-relevant categories are crawled; Sports, Entertainment, Mentions and Climate and Weather (daily temperature
brackets) are skipped on purpose.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the series list, events for the first N Economics/Financials series, daily candlesticks for one
                market per series and one page of trades for the first market
  limit=None -> all relevant series; events; candlesticks and trades for every market (resumable: existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

B = "https://api.elections.kalshi.com/trade-api/v2/"
CATS = [
    "Economics",
    "Financials",
    "Politics",
    "Elections",
    "Companies",
    "Crypto",
    "Commodities",
    "World",
    "Science and Technology",
    "Health",
    "Transportation",
    "Exotics",
]
FIRST = ["Economics", "Financials"]
PRIORITY = ["KXFED", "KXFEDDECISION", "KXCPI", "KXGDP", "KXPAYROLLS", "KXU3", "KXRATECUTCOUNT"]


def _pages(path, params, key, max_pages=None):
    cursor, n = None, 0
    while True:
        p = dict(params)
        if cursor:
            p["cursor"] = cursor
        d = http.get_json(B + path, params=p)
        rows = d.get(key) or []
        for r in rows:
            yield r
        cursor = d.get("cursor")
        n += 1
        if not cursor or not rows or (max_pages and n >= max_pages):
            return


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    series = list(http.get_json(B + "series", params={"limit": 10000}).get("series") or [])
    series = [s for s in series if s.get("category") in CATS]
    series.sort(
        key=lambda s: (
            PRIORITY.index(s["ticker"]) if s["ticker"] in PRIORITY else 99,
            FIRST.index(s["category"]) if s["category"] in FIRST else 99,
            s["ticker"],
        )
    )
    _write(out / "series.jsonl", series)
    files, n_events, n_markets, n_candles, n_trades = [str(out / "series.jsonl")], 0, 0, 0, 0
    todo = series[:limit] if limit else series
    for s in todo:
        tk = s["ticker"]
        ev_path = out / "events" / (tk + ".jsonl")
        if not ev_path.exists():
            events = []
            for st in ("open", "closed", "settled"):  # the events route returns one status at a time
                events += list(_pages("events", {"series_ticker": tk, "status": st, "with_nested_markets": "true", "limit": 200}, "events"))
            _write(ev_path, events)
            hist = list(_pages("historical/markets", {"series_ticker": tk, "limit": 1000}, "markets"))
            if hist:  # markets archived past the live cutoff
                _write(out / "historical" / (tk + ".jsonl"), hist)
        else:
            events = [json.loads(x) for x in ev_path.read_text(encoding="utf-8").splitlines() if x]
        n_events += len(events)
        markets = [m for e in events for m in (e.get("markets") or [])]
        n_markets += len(markets)
        files.append(str(ev_path))
        for m in markets[:1] if limit else markets:
            cp = out / "candles" / (m["ticker"] + ".json")
            if not cp.exists() and m.get("open_time") and m.get("close_time"):
                from datetime import datetime

                f = lambda t: int(datetime.strptime(t[:19], "%Y-%m-%dT%H:%M:%S").timestamp())  # noqa: E731
                try:
                    c = http.get_json(
                        B + "series/%s/markets/%s/candlesticks" % (tk, m["ticker"]),
                        params={"start_ts": f(m["open_time"]), "end_ts": f(m["close_time"]) + 86400, "period_interval": 1440},
                    )
                    cp.parent.mkdir(parents=True, exist_ok=True)
                    cp.write_text(json.dumps(c), encoding="utf-8")
                    n_candles += len(c.get("candlesticks") or [])
                    files.append(str(cp))
                except http.FetchError:
                    pass  # archived markets can 404 on the live candlestick route
            tp = out / "trades" / (m["ticker"] + ".jsonl")
            if not tp.exists():
                rows = list(_pages("markets/trades", {"ticker": m["ticker"], "limit": 1000}, "trades", 1 if limit else None))
                _write(tp, rows)
                n_trades += len(rows)
                files.append(str(tp))
    return {
        "files": files[:20],
        "records": n_events + n_markets + n_candles + n_trades,
        "notes": "%d series, %d events, %d markets, %d candles, %d trades" % (len(series), n_events, n_markets, n_candles, n_trades),
    }
