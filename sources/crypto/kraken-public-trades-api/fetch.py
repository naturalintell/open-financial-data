"""Fetch kraken-public-trades-api: Kraken's complete public trade history through the keyless REST API.

  GET https://api.kraken.com/0/public/AssetPairs                  all tradable pairs (about 1,400)
  GET https://api.kraken.com/0/public/Trades?pair=XBTUSD&since={cursor}&count=1000
        returns up to 1000 trades after `since` (nanosecond cursor, 0 = from the first trade in 2013) and a new `last` cursor.
        Each trade: [price, volume, time, side b/s, type m/l, misc, trade_id]
The public rate limit is about one call per second per IP, so the full history is slow.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: AssetPairs, then N pages (1000 trades each) of XBTUSD trades from the very first trade (since=0)
                plus N pages of ETHUSD, written as JSON-lines
  limit=None -> every pair from since=0 until the cursor stops advancing; one JSON-lines file per pair; the cursor is
                stored in <pair>.cursor so an interrupted run resumes where it stopped
"""

import json
import time
from pathlib import Path

from ofd import http

API = "https://api.kraken.com/0/public/"


def _call(path, params):
    time.sleep(1.05)
    for attempt in range(6):
        r = http.get_json(API + path, params=params, retries=6)
        errs = r.get("error") or []
        if not errs:
            return r["result"]
        if any("Rate limit" in e or "Too many" in e for e in errs):
            time.sleep(10 * (attempt + 1))
            continue
        raise http.FetchError("Kraken error %s for %s" % (errs, path))
    raise http.FetchError("Kraken rate limit persisted for " + path)


def _pair_trades(out_dir, pair, max_pages=None):
    """Page one pair forward from the saved cursor; returns (trades written, pages)."""
    data = Path(out_dir) / "trades" / (pair + ".jsonl")
    cur = Path(out_dir) / "trades" / (pair + ".cursor")
    data.parent.mkdir(parents=True, exist_ok=True)
    since = cur.read_text().strip() if cur.exists() else "0"
    total, pages = 0, 0
    with open(data, "a", encoding="utf-8") as fh:
        while max_pages is None or pages < max_pages:
            res = _call("Trades", {"pair": pair, "since": since, "count": 1000})
            key = [k for k in res if k != "last"][0]
            rows = res[key]
            for row in rows:
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            total += len(rows)
            pages += 1
            nxt = str(res["last"])
            fh.flush()
            cur.write_text(nxt)
            if not rows or nxt == since:
                break
            since = nxt
    return total, pages


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pairs = _call("AssetPairs", {})
    (out_dir / "asset_pairs.json").write_text(json.dumps(pairs, indent=1))
    files, n = [str(out_dir / "asset_pairs.json")], 0
    if limit is not None:
        for pair in ("XBTUSD", "ETHUSD"):
            t, _ = _pair_trades(out_dir, pair, max_pages=max(1, limit))
            n += t
            files.append(str(out_dir / "trades" / (pair + ".jsonl")))
        return {"files": files, "records": n, "notes": "%d trades from the first trade of each pair; %d pairs listed" % (n, len(pairs))}
    for pair in pairs:
        t, _ = _pair_trades(out_dir, pair)
        n += t
        files.append(str(out_dir / "trades" / (pair + ".jsonl")))
    return {"files": files[:200], "records": n, "notes": "%d pairs" % len(pairs)}
