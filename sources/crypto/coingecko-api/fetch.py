"""Fetch coingecko-api: CoinGecko public API (v3), no key required.

Saved files:
  coins_list.json          every coin id/symbol/name with contract addresses per chain (include_platform=true)
  markets.jsonl            /coins/markets rows (price, market cap, rank, volume, supply, ATH/ATL), 250 per page, by rank
  exchanges.jsonl          /exchanges (trust score, volume, country, year established, description)
  categories.json          /coins/categories (market cap, volume by category)
  details/<id>.json        /coins/<id>: description text, links, categories, genesis date, hashing algorithm, platforms
  charts/<id>.json         /coins/<id>/market_chart daily prices, market caps, volumes for the last 365 days
                           (older history is paid-plan only)

The public tier allows about 5-15 calls a minute, so calls are paced (6.5 s without a key). An optional free
Demo key in COINGECKO_DEMO_API_KEY (not required) is sent as x-cg-demo-api-key and shortens the pacing to 2.2 s.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N ranked coins get details + chart; markets page 1 trimmed to 50 rows;
                first exchanges page trimmed to 50 rows; coins_list and categories are always whole.
  limit=None -> every market page, every exchanges page, details and chart for every coin in markets order
                (resumable: existing detail/chart files skipped). About 3 days with no key (about 40,000 calls at 6.5 s), about a day with a Demo key.
"""

import json
import time
from pathlib import Path

from ofd import config, http

API = "https://api.coingecko.com/api/v3"
_last = [0.0]


def _call(path, params=None):
    key = config.get("COINGECKO_DEMO_API_KEY")
    pace = 2.2 if key else 6.5
    wait = _last[0] + pace - time.time()
    if wait > 0:
        time.sleep(wait)
    headers = {"x-cg-demo-api-key": key} if key else None
    try:
        return http.get_json(API + path, params=params, headers=headers, retries=6)
    finally:
        _last[0] = time.time()


def _write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0

    coins = _call("/coins/list", {"include_platform": "true"})
    _write_json(out_dir / "coins_list.json", coins)
    files.append(str(out_dir / "coins_list.json"))
    records += len(coins)

    cats = _call("/coins/categories")
    _write_json(out_dir / "categories.json", cats)
    files.append(str(out_dir / "categories.json"))
    records += len(cats)

    ranked = []
    with open(out_dir / "markets.jsonl", "w", encoding="utf-8") as fh:
        page = 1
        while True:
            rows = _call(
                "/coins/markets",
                {
                    "vs_currency": "usd",
                    "order": "market_cap_desc",
                    "per_page": 250,
                    "page": page,
                    "sparkline": "false",
                    "price_change_percentage": "1h,24h,7d,30d,1y",
                },
            )
            if limit is not None:
                rows = rows[:50]
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                ranked.append(r["id"])
            records += len(rows)
            if limit is not None or len(rows) < 250:
                break
            page += 1
    files.append(str(out_dir / "markets.jsonl"))

    with open(out_dir / "exchanges.jsonl", "w", encoding="utf-8") as fh:
        page = 1
        while True:
            rows = _call("/exchanges", {"per_page": 250, "page": page})
            if limit is not None:
                rows = rows[:50]
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            records += len(rows)
            if limit is not None or len(rows) < 250:
                break
            page += 1
    files.append(str(out_dir / "exchanges.jsonl"))

    # coins with a market cap first, then the rest of coins_list
    seen = set(ranked)
    order = ranked + [c["id"] for c in coins if c["id"] not in seen]
    if limit is not None:
        order = order[:limit]
    for cid in order:
        d = out_dir / "details" / (cid + ".json")
        if not d.exists():
            detail = _call(
                "/coins/" + cid,
                {
                    "localization": "false",
                    "tickers": "false",
                    "market_data": "false",
                    "community_data": "true",
                    "developer_data": "true",
                    "sparkline": "false",
                },
            )
            _write_json(d, detail)
            records += 1
        files.append(str(d))
        c = out_dir / "charts" / (cid + ".json")
        if not c.exists():
            chart = _call("/coins/%s/market_chart" % cid, {"vs_currency": "usd", "days": 365, "interval": "daily"})
            _write_json(c, chart)
            records += len(chart.get("prices", []))
        files.append(str(c))
    return {"files": files, "records": records, "notes": "%d coins in coins_list; %d coins with details+chart" % (len(coins), len(order))}
